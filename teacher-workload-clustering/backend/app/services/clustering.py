"""
K-Means Clustering service.

Algorithm configuration (fixed by research):
  K = 3, init='k-means++', random_state=42, n_init=10 explicit trials,
  max_iter=300, tol=0.0001
  Labels: internal 0 -> C1, 1 -> C2, 2 -> C3
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans, kmeans_plusplus
from sklearn.utils.extmath import row_norms
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.models import (
    Analysis,
    AnalysisStatusEnum,
    ClusterCentroid,
    ClusteringRun,
    ClusteringStatusEnum,
    ClusteringTrial,
)

# ─────────────────────── constants ──────────────────────────────

LABEL_MAP = {0: "C1", 1: "C2", 2: "C3"}
CLUSTER_COLORS = {"C1": "#406D5A", "C2": "#F7DA88", "C3": "#84B39A"}
RESULTS_DIR = BASE_DIR / "results"


def _results_path(run_id: int) -> Path:
    p = RESULTS_DIR / str(run_id)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _safe(val: Any) -> Any:
    """Convert numpy/nan/inf values to JSON-safe Python primitives."""
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        v = float(val)
        if math.isnan(v) or math.isinf(v):
            return None
        return v
    if isinstance(val, (np.bool_, bool)):
        return bool(val)
    if isinstance(val, np.ndarray):
        return [_safe(x) for x in val.tolist()]
    return val


# ─────────────────────── data loading ───────────────────────────

def _load_final_data(analysis_id: int) -> pd.DataFrame:
    """Load final.csv produced by preprocessing step 7 (standardize)."""
    path = BASE_DIR / "processed" / str(analysis_id) / "final.csv"
    if not path.exists():
        step_path = BASE_DIR / "processed" / str(analysis_id) / "standardize.csv"
        if step_path.exists():
            path = step_path
        else:
            raise FileNotFoundError(
                f"Dataset final belum ditemukan untuk analisis {analysis_id}. "
                "Selesaikan seluruh 7 tahapan preprocessing terlebih dahulu."
            )
    df = pd.read_csv(path)
    required = ["z_jam_mengajar", "z_jam_ekuivalen"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Dataset final tidak memiliki kolom wajib: {missing}")

    # Filter out any rows with NaN in feature columns just in case
    df = df[df["z_jam_mengajar"].notna() & df["z_jam_ekuivalen"].notna()].copy()
    if len(df) < 3:
        raise ValueError(
            f"Jumlah baris valid ({len(df)}) kurang dari jumlah cluster (K=3)."
        )
    return df


# ─────────────────────── 10 trials ──────────────────────────────

def _run_10_trials(X: np.ndarray) -> tuple[int, int, list[dict], KMeans]:
    """
    Execute 10 explicit K-Means trials with deterministic seeds derived from RandomState(42).
    Returns (best_trial_1indexed, best_seed, trials_info_list, best_km_model).
    """
    rng = np.random.RandomState(42)
    seeds = rng.randint(0, 100_000, size=10).tolist()

    trials: list[dict] = []
    models: list[KMeans] = []
    for i, seed in enumerate(seeds):
        km = KMeans(
            n_clusters=3,
            init="k-means++",
            n_init=1,
            max_iter=300,
            tol=0.0001,
            random_state=seed,
        )
        km.fit(X)
        trials.append({
            "trial": i + 1,
            "seed": int(seed),
            "inertia": float(km.inertia_),
            "n_iterations": int(km.n_iter_),
            "converged": bool(km.n_iter_ < 300),
            "is_best": False,
        })
        models.append(km)

    best_idx = min(range(len(trials)), key=lambda i: trials[i]["inertia"])
    trials[best_idx]["is_best"] = True
    best_seed = trials[best_idx]["seed"]
    best_trial = trials[best_idx]["trial"]
    best_km = models[best_idx]
    return best_trial, best_seed, trials, best_km


# ─────────────────────── centroid history ───────────────────────

def _track_centroid_history(X: np.ndarray, best_seed: int, best_km: KMeans) -> list[dict]:
    """
    Reproduce sklearn's K-Means++ initialization and Lloyd iterations step-by-step
    to record exact centroid movement from iteration 0 through convergence,
    and verify parity against best_km.cluster_centers_.
    """
    X_mean = X.mean(axis=0)
    X_centered = X - X_mean
    x_sq_norms = row_norms(X_centered, squared=True)

    centers_init_c, _ = kmeans_plusplus(
        X_centered,
        n_clusters=3,
        random_state=best_seed,
        x_squared_norms=x_sq_norms,
    )
    centroids = (centers_init_c + X_mean).copy()
    tol_scaled = float(np.mean(np.var(X, axis=0)) * 0.0001)

    history: list[dict] = [
        {
            "iteration": 0,
            "shift": None,
            "C1": [_safe(centroids[0, 0]), _safe(centroids[0, 1])],
            "C2": [_safe(centroids[1, 0]), _safe(centroids[1, 1])],
            "C3": [_safe(centroids[2, 0]), _safe(centroids[2, 1])],
        }
    ]

    for iteration in range(1, 301):
        dists = np.linalg.norm(X[:, np.newaxis, :] - centroids[np.newaxis, :, :], axis=2)
        labels = np.argmin(dists, axis=1)

        new_centroids = np.zeros_like(centroids)
        for k in range(3):
            mask = labels == k
            if mask.sum() > 0:
                new_centroids[k] = X[mask].mean(axis=0)
            else:
                new_centroids[k] = centroids[k]

        shift_sq = float(np.sum((new_centroids - centroids) ** 2))
        shift_norm = float(np.sqrt(shift_sq))
        centroids = new_centroids

        history.append({
            "iteration": iteration,
            "shift": _safe(shift_norm),
            "C1": [_safe(centroids[0, 0]), _safe(centroids[0, 1])],
            "C2": [_safe(centroids[1, 0]), _safe(centroids[1, 1])],
            "C3": [_safe(centroids[2, 0]), _safe(centroids[2, 1])],
        })

        if shift_sq <= tol_scaled:
            break

    # Verify final manual centroids match sklearn model within tight tolerance
    if not np.allclose(centroids, best_km.cluster_centers_, atol=1e-4):
        raise ValueError(
            "Verifikasi centroid history gagal: hasil iterasi manual berbeda dengan model scikit-learn."
        )

    return history


# ─────────────────────── label assignment & stats ───────────────

def _assign_labels(km: KMeans, df: pd.DataFrame) -> pd.DataFrame:
    """Add cluster_label (C1/C2/C3) column based on internal labels (0->C1, 1->C2, 2->C3)."""
    df = df.copy()
    df["cluster_label"] = [LABEL_MAP[int(lbl)] for lbl in km.labels_]
    return df


def _compute_cluster_stats(df: pd.DataFrame) -> dict[str, dict]:
    """Compute per-cluster counts, percentages, raw means, stds, and z-score means."""
    stats: dict[str, dict] = {}
    total = len(df)
    for label in ["C1", "C2", "C3"]:
        sub = df[df["cluster_label"] == label]
        count = int(len(sub))

        def _col_stats(col_name: str) -> tuple[float | None, float | None, float | None, float | None]:
            if col_name not in sub.columns or count == 0:
                return None, None, None, None
            s = pd.to_numeric(sub[col_name], errors="coerce").dropna()
            if len(s) == 0:
                return None, None, None, None
            return (
                _safe(s.mean()),
                _safe(s.std(ddof=0)),
                _safe(s.min()),
                _safe(s.max()),
            )

        mean_jm, std_jm, min_jm, max_jm = _col_stats("Jumlah Jam Mengajar/Minggu")
        mean_je, std_je, min_je, max_je = _col_stats("Jam Ekuivalen Tugas Tambahan")
        z_jm_mean, _, _, _ = _col_stats("z_jam_mengajar")
        z_je_mean, _, _, _ = _col_stats("z_jam_ekuivalen")

        stats[label] = {
            "count": count,
            "percentage": round(count / total * 100, 2) if total > 0 else 0.0,
            "mean_jam_mengajar": mean_jm,
            "std_jam_mengajar": std_jm,
            "min_jam_mengajar": min_jm,
            "max_jam_mengajar": max_jm,
            "mean_jam_ekuivalen": mean_je,
            "std_jam_ekuivalen": std_je,
            "min_jam_ekuivalen": min_je,
            "max_jam_ekuivalen": max_je,
            "z_jam_mengajar": z_jm_mean,
            "z_jam_ekuivalen": z_je_mean,
        }
    return stats


# ─────────────────────── main runner ────────────────────────────

def execute_clustering_for_run(db: Session, run: ClusteringRun) -> ClusteringRun:
    """
    Execute K-Means clustering on the final preprocessed dataset for an existing ClusteringRun.
    Updates DB records and writes files to backend/results/{run_id}/.
    """
    analysis_id = run.analysis_id
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise ValueError(f"Analisis {analysis_id} tidak ditemukan")
    if analysis.status != AnalysisStatusEnum.completed:
        raise ValueError(
            f"Preprocessing analisis {analysis_id} belum selesai (status={analysis.status.value})"
        )

    try:
        # 1. Load final preprocessed data
        df = _load_final_data(analysis_id)
        X = df[["z_jam_mengajar", "z_jam_ekuivalen"]].values.astype(float)

        # 2. Run 10 explicit trials
        best_trial, best_seed, trials_info, best_km = _run_10_trials(X)

        # 3. Assign C1/C2/C3 labels
        df = _assign_labels(best_km, df)

        # 4. Compute statistics
        cluster_stats = _compute_cluster_stats(df)

        # 5. Track and verify centroid history
        history = _track_centroid_history(X, best_seed, best_km)

        # 6. Persist files to backend/results/{run_id}/
        rdir = _results_path(run.id)
        df.to_csv(rdir / "cluster_results.csv", index=False)
        (rdir / "trials.json").write_text(
            json.dumps(trials_info, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (rdir / "centroid_history.json").write_text(
            json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        centroids_dict = {
            LABEL_MAP[k]: {
                "z_jam_mengajar": _safe(best_km.cluster_centers_[k, 0]),
                "z_jam_ekuivalen": _safe(best_km.cluster_centers_[k, 1]),
            }
            for k in range(3)
        }

        cluster_distribution = [
            {
                "label": label,
                "count": cluster_stats[label]["count"],
                "pct": cluster_stats[label]["percentage"],
            }
            for label in ["C1", "C2", "C3"]
        ]

        summary = {
            "run_id": run.id,
            "analysis_id": analysis_id,
            "best_trial": best_trial,
            "best_seed": best_seed,
            "best_inertia": _safe(best_km.inertia_),
            "n_iterations": int(best_km.n_iter_),
            "converged": bool(best_km.n_iter_ < 300),
            "total_data": int(len(df)),
            "cluster_stats": cluster_stats,
            "cluster_distribution": cluster_distribution,
            "centroids": centroids_dict,
        }
        (rdir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        # 7. Persist trial records
        for t in trials_info:
            db.add(ClusteringTrial(
                run_id=run.id,
                trial_number=t["trial"],
                seed=t["seed"],
                inertia=t["inertia"],
                n_iterations=t["n_iterations"],
                converged=t["converged"],
                is_best=t["is_best"],
            ))

        # 8. Persist centroid records
        for k in range(3):
            label = LABEL_MAP[k]
            st = cluster_stats[label]
            db.add(ClusterCentroid(
                run_id=run.id,
                cluster_label=label,
                z_jam_mengajar=float(best_km.cluster_centers_[k, 0]),
                z_jam_ekuivalen=float(best_km.cluster_centers_[k, 1]),
                mean_jam_mengajar=st.get("mean_jam_mengajar"),
                mean_jam_ekuivalen=st.get("mean_jam_ekuivalen"),
                member_count=st["count"],
            ))

        # 9. Update run & analysis metadata (do NOT set silhouette_score here — Prompt 5)
        run.best_trial = best_trial
        run.best_seed = best_seed
        run.best_inertia = float(best_km.inertia_)
        run.n_iterations = int(best_km.n_iter_)
        run.converged = bool(best_km.n_iter_ < 300)
        run.total_data = int(len(df))
        run.status = ClusteringStatusEnum.completed
        run.completed_at = datetime.now(timezone.utc)
        run.result_path = str(rdir)

        analysis.n_clusters = 3
        analysis.max_iter = 300
        analysis.random_state = 42
        analysis.result_path = str(rdir)

        db.commit()
        db.refresh(run)
        return run

    except Exception as exc:
        db.rollback()
        run_ref = db.query(ClusteringRun).filter(ClusteringRun.id == run.id).first()
        if run_ref:
            run_ref.status = ClusteringStatusEnum.failed
            run_ref.error_message = str(exc)[:2000]
            run_ref.completed_at = datetime.now(timezone.utc)
            db.commit()
        raise


# ─────────────────────── query helpers ──────────────────────────

def _run_results_csv(run: ClusteringRun) -> pd.DataFrame:
    if not run.result_path:
        raise FileNotFoundError("Run tidak memiliki result_path")
    path = Path(run.result_path) / "cluster_results.csv"
    if not path.exists():
        raise FileNotFoundError(f"cluster_results.csv tidak ditemukan di {path}")
    return pd.read_csv(path)


def get_summary(run: ClusteringRun) -> dict:
    if not run.result_path:
        return {}
    path = Path(run.result_path) / "summary.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def get_centroid_history(run: ClusteringRun) -> list[dict]:
    if not run.result_path:
        return []
    path = Path(run.result_path) / "centroid_history.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def get_inertia_trials(run: ClusteringRun) -> list[dict]:
    if not run.result_path:
        return []
    path = Path(run.result_path) / "trials.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def get_cluster_results(
    run: ClusteringRun,
    page: int = 1,
    per_page: int = 50,
    search: str = "",
    cluster_filter: str = "",
    school_filter: str = "",
    sort_col: str = "",
    sort_dir: str = "asc",
) -> dict:
    """Return paginated, filtered, sorted cluster results from cluster_results.csv."""
    df = _run_results_csv(run)

    if search:
        s_lower = search.strip().lower()
        mask = pd.Series(False, index=df.index)
        for col in ["Nama Guru SMA", "Nama Sekolah SMA", "Jabatan Tambahan"]:
            if col in df.columns:
                mask = mask | df[col].astype(str).str.lower().str.contains(s_lower, na=False, regex=False)
        df = df[mask]

    if cluster_filter and "cluster_label" in df.columns:
        df = df[df["cluster_label"] == cluster_filter]

    if school_filter and "Nama Sekolah SMA" in df.columns:
        df = df[df["Nama Sekolah SMA"].astype(str) == school_filter]

    if sort_col and sort_col in df.columns:
        df = df.sort_values(sort_col, ascending=(sort_dir != "desc"), na_position="last")

    total = int(len(df))
    total_pages = max(1, math.ceil(total / per_page))
    page = max(1, min(page, total_pages))
    start = (page - 1) * per_page
    page_df = df.iloc[start : start + per_page]

    records = []
    for _, row in page_df.iterrows():
        rec = {}
        for col in page_df.columns:
            val = row[col]
            if isinstance(val, str):
                rec[col] = val
            elif pd.isna(val):
                rec[col] = None
            elif isinstance(val, (np.integer,)):
                rec[col] = int(val)
            elif isinstance(val, (np.floating, float)):
                v = float(val)
                rec[col] = None if (math.isnan(v) or math.isinf(v)) else round(v, 6)
            elif isinstance(val, (np.bool_, bool)):
                rec[col] = bool(val)
            else:
                rec[col] = str(val)
        records.append(rec)

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "data": records,
    }


def get_schools_list(run: ClusteringRun) -> list[str]:
    df = _run_results_csv(run)
    if "Nama Sekolah SMA" not in df.columns:
        return []
    return sorted(df["Nama Sekolah SMA"].dropna().astype(str).unique().tolist())


# ─────────────────────── export: Excel ──────────────────────────

def build_export_excel(run: ClusteringRun) -> bytes:
    """
    Build a 6-sheet Excel export:
      1. Ringkasan
      2. Distribusi Cluster
      3. Centroid
      4. Iterasi Centroid
      5. Perbandingan Inertia
      6. Tabel Hasil
    """
    buf = BytesIO()
    df_results = _run_results_csv(run)
    summary = get_summary(run)
    history = get_centroid_history(run)
    trials = get_inertia_trials(run)

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        # Sheet 1: Ringkasan
        ring_data = {
            "Parameter": [
                "Run ID", "Analysis ID", "Status", "Total Data", "Jumlah Cluster (K)",
                "Metode Inisialisasi", "Jumlah Percobaan (n_init)", "Maks Iterasi", "Toleransi",
                "Random State Base", "Percobaan Terbaik", "Seed Terbaik", "Inertia Terbaik",
                "Jumlah Iterasi", "Konvergen", "Waktu Mulai", "Waktu Selesai",
            ],
            "Nilai": [
                run.id, run.analysis_id, run.status.value if run.status else "",
                run.total_data, run.n_clusters,
                run.init_method, run.n_init_trials, run.max_iter, run.tol,
                run.random_state_base, run.best_trial, run.best_seed,
                round(run.best_inertia, 6) if run.best_inertia is not None else None,
                run.n_iterations, "Ya" if run.converged else "Tidak",
                run.started_at.isoformat() if run.started_at else "",
                run.completed_at.isoformat() if run.completed_at else "",
            ],
        }
        pd.DataFrame(ring_data).to_excel(writer, sheet_name="Ringkasan", index=False)

        # Sheet 2: Distribusi Cluster
        cluster_stats = summary.get("cluster_stats", {})
        dist_rows = []
        for label in ["C1", "C2", "C3"]:
            st = cluster_stats.get(label, {})
            dist_rows.append({
                "Cluster": label,
                "Jumlah Anggota": st.get("count", 0),
                "Persentase (%)": st.get("percentage", 0),
                "Rata-rata Jam Mengajar": st.get("mean_jam_mengajar"),
                "Std Jam Mengajar": st.get("std_jam_mengajar"),
                "Rata-rata Jam Ekuivalen": st.get("mean_jam_ekuivalen"),
                "Std Jam Ekuivalen": st.get("std_jam_ekuivalen"),
                "Z-Score Jam Mengajar (Mean)": st.get("z_jam_mengajar"),
                "Z-Score Jam Ekuivalen (Mean)": st.get("z_jam_ekuivalen"),
            })
        pd.DataFrame(dist_rows).to_excel(writer, sheet_name="Distribusi Cluster", index=False)

        # Sheet 3: Centroid
        centroid_data = summary.get("centroids", {})
        centroid_rows = []
        for label in ["C1", "C2", "C3"]:
            st = cluster_stats.get(label, {})
            cd = centroid_data.get(label, {})
            centroid_rows.append({
                "Cluster": label,
                "Z Jam Mengajar": cd.get("z_jam_mengajar"),
                "Z Jam Ekuivalen": cd.get("z_jam_ekuivalen"),
                "Rata-rata Jam Mengajar": st.get("mean_jam_mengajar"),
                "Rata-rata Jam Ekuivalen": st.get("mean_jam_ekuivalen"),
                "Jumlah Anggota": st.get("count", 0),
            })
        pd.DataFrame(centroid_rows).to_excel(writer, sheet_name="Centroid", index=False)

        # Sheet 4: Iterasi Centroid
        iter_rows = []
        for h in history:
            iter_rows.append({
                "Iterasi": h["iteration"],
                "Shift": h.get("shift"),
                "C1 Z-Jam Mengajar": h["C1"][0] if h.get("C1") else None,
                "C1 Z-Jam Ekuivalen": h["C1"][1] if h.get("C1") else None,
                "C2 Z-Jam Mengajar": h["C2"][0] if h.get("C2") else None,
                "C2 Z-Jam Ekuivalen": h["C2"][1] if h.get("C2") else None,
                "C3 Z-Jam Mengajar": h["C3"][0] if h.get("C3") else None,
                "C3 Z-Jam Ekuivalen": h["C3"][1] if h.get("C3") else None,
            })
        pd.DataFrame(iter_rows).to_excel(writer, sheet_name="Iterasi Centroid", index=False)

        # Sheet 5: Perbandingan Inertia
        pd.DataFrame(trials).to_excel(writer, sheet_name="Perbandingan Inertia", index=False)

        # Sheet 6: Tabel Hasil
        df_results.to_excel(writer, sheet_name="Tabel Hasil", index=False)

    buf.seek(0)
    return buf.read()


# ─────────────────────── export: PDF ────────────────────────────

def _pdf_escape(text: str) -> str:
    """Escape characters for PDF literal strings and ensure WinAnsi/ASCII safety."""
    clean = (
        str(text)
        .encode("latin-1", errors="replace")
        .decode("latin-1")
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )
    return clean


def _build_native_pdf(run: ClusteringRun, analysis_name: str, dataset_name: str) -> bytes:
    """
    Pure-Python PDF 1.4 generator with Helvetica / Helvetica-Bold fonts and structured tables.
    Zero external dependencies — always produces valid %PDF-1.4 bytes.
    """
    summary = get_summary(run)
    cluster_stats = summary.get("cluster_stats", {})
    centroids = summary.get("centroids", {})
    trials = get_inertia_trials(run)

    # Page canvas state (A4 = 595 x 842 pt)
    PAGE_W, PAGE_H = 595.0, 842.0
    MARGIN_X = 48.0
    pages_cmds: list[list[str]] = [[]]
    y = PAGE_H - 52.0

    def cur() -> list[str]:
        return pages_cmds[-1]

    def ensure_space(needed: float):
        nonlocal y
        if y - needed < 52.0:
            pages_cmds.append([])
            y = PAGE_H - 52.0

    def draw_text(x: float, y_pos: float, text: str, size: float = 10, bold: bool = False, rgb=(0.14, 0.20, 0.18)):
        font = "/F2" if bold else "/F1"
        r, g, b = rgb
        cur().append(
            f"BT {font} {size:.1f} Tf {r:.3f} {g:.3f} {b:.3f} rg "
            f"1 0 0 1 {x:.2f} {y_pos:.2f} Tm ({_pdf_escape(text)}) Tj ET"
        )

    def draw_rect(x: float, y_pos: float, w: float, h: float, fill_rgb=None, stroke_rgb=None):
        ops = []
        if fill_rgb:
            ops.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb:
            ops.append(f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG 0.5 w")
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        cur().append("q " + " ".join(ops) + f" {x:.2f} {y_pos:.2f} {w:.2f} {h:.2f} re {op} Q")

    def draw_table(headers: list[str], rows: list[list[str]], col_widths: list[float]):
        nonlocal y
        row_h = 18.0
        total_w = sum(col_widths)
        ensure_space(row_h * 2 + 10)

        # Header row
        draw_rect(MARGIN_X, y - row_h, total_w, row_h, fill_rgb=(0.251, 0.427, 0.353), stroke_rgb=(0.76, 0.82, 0.79))
        cx = MARGIN_X
        for h_txt, w in zip(headers, col_widths):
            draw_text(cx + 5, y - 12.5, h_txt, size=8.5, bold=True, rgb=(1.0, 1.0, 1.0))
            cx += w
        y -= row_h

        for idx, row in enumerate(rows):
            if y - row_h < 52.0:
                pages_cmds.append([])
                y = PAGE_H - 52.0
                draw_rect(MARGIN_X, y - row_h, total_w, row_h, fill_rgb=(0.251, 0.427, 0.353), stroke_rgb=(0.76, 0.82, 0.79))
                cx = MARGIN_X
                for h_txt, w in zip(headers, col_widths):
                    draw_text(cx + 5, y - 12.5, h_txt, size=8.5, bold=True, rgb=(1.0, 1.0, 1.0))
                    cx += w
                y -= row_h

            bg = (0.95, 0.97, 0.96) if idx % 2 == 1 else (1.0, 1.0, 1.0)
            draw_rect(MARGIN_X, y - row_h, total_w, row_h, fill_rgb=bg, stroke_rgb=(0.82, 0.86, 0.84))
            cx = MARGIN_X
            for cell, w in zip(row, col_widths):
                max_chars = max(4, int((w - 8) / 4.6))
                txt = str(cell)
                if len(txt) > max_chars:
                    txt = txt[: max_chars - 2] + ".."
                draw_text(cx + 5, y - 12.5, txt, size=8.2, bold=False)
                cx += w
            y -= row_h
        y -= 12.0

    # Header Banner
    draw_rect(MARGIN_X, y - 44, PAGE_W - 2 * MARGIN_X, 44, fill_rgb=(0.141, 0.204, 0.180))
    draw_text(MARGIN_X + 14, y - 20, "Laporan Hasil K-Means Clustering", size=15, bold=True, rgb=(1, 1, 1))
    draw_text(MARGIN_X + 14, y - 35, f"Teacher Workload Clustering  |  Run #{run.id}  |  {analysis_name}", size=9, rgb=(0.85, 0.92, 0.89))
    y -= 62.0

    # Section 1: Parameter & Ringkasan Run
    draw_text(MARGIN_X, y, "1. Ringkasan dan Konfigurasi Model", size=11, bold=True, rgb=(0.251, 0.427, 0.353))
    y -= 14.0
    draw_table(
        ["Parameter", "Nilai", "Parameter", "Nilai"],
        [
            ["Run ID", f"#{run.id}", "Dataset Sumber", dataset_name or "-"],
            ["Jumlah Cluster (K)", str(run.n_clusters), "Total Data Guru", str(run.total_data or 0)],
            ["Metode Inisialisasi", str(run.init_method), "Percobaan (n_init)", str(run.n_init_trials)],
            ["Maks Iterasi", str(run.max_iter), "Toleransi", str(run.tol)],
            ["Random State", str(run.random_state_base), "Percobaan Terbaik", f"#{run.best_trial} (seed {run.best_seed})"],
            ["Inertia Terbaik", f"{run.best_inertia:.6f}" if run.best_inertia is not None else "-",
             "Iterasi / Konvergen", f"{run.n_iterations} ({'Ya' if run.converged else 'Tidak'})"],
        ],
        [120, 125, 125, 129],
    )

    # Section 2: Distribusi & Statistik Cluster
    ensure_space(100)
    draw_text(MARGIN_X, y, "2. Distribusi dan Statistik Cluster (C1, C2, C3)", size=11, bold=True, rgb=(0.251, 0.427, 0.353))
    y -= 14.0
    dist_rows = []
    for lbl in ["C1", "C2", "C3"]:
        st = cluster_stats.get(lbl, {})
        dist_rows.append([
            lbl,
            str(st.get("count", 0)),
            f"{st.get('percentage', 0):.2f}%",
            f"{st['mean_jam_mengajar']:.2f}" if st.get("mean_jam_mengajar") is not None else "-",
            f"{st['mean_jam_ekuivalen']:.2f}" if st.get("mean_jam_ekuivalen") is not None else "-",
        ])
    draw_table(
        ["Cluster", "Jumlah Guru", "Persentase", "Rata-rata Jam Mengajar", "Rata-rata Jam Ekuivalen"],
        dist_rows,
        [70, 90, 85, 127, 127],
    )

    # Section 3: Centroid Akhir
    ensure_space(100)
    draw_text(MARGIN_X, y, "3. Posisi Centroid Akhir (Skala Z-Score)", size=11, bold=True, rgb=(0.251, 0.427, 0.353))
    y -= 14.0
    cent_rows = []
    for lbl in ["C1", "C2", "C3"]:
        cd = centroids.get(lbl, {})
        st = cluster_stats.get(lbl, {})
        cent_rows.append([
            lbl,
            f"{cd['z_jam_mengajar']:.6f}" if cd.get("z_jam_mengajar") is not None else "-",
            f"{cd['z_jam_ekuivalen']:.6f}" if cd.get("z_jam_ekuivalen") is not None else "-",
            str(st.get("count", 0)),
        ])
    draw_table(
        ["Cluster", "Z-Score Jam Mengajar", "Z-Score Jam Ekuivalen", "Jumlah Anggota"],
        cent_rows,
        [90, 150, 150, 109],
    )

    # Section 4: Perbandingan 10 Percobaan Inertia
    if trials:
        ensure_space(130)
        draw_text(MARGIN_X, y, "4. Perbandingan Inertia 10 Percobaan Inisialisasi", size=11, bold=True, rgb=(0.251, 0.427, 0.353))
        y -= 14.0
        trial_rows = [
            [
                f"Percobaan {t['trial']}",
                str(t["seed"]),
                f"{t['inertia']:.6f}" if t.get("inertia") is not None else "-",
                str(t.get("n_iterations", "-")),
                "Terbaik" if t.get("is_best") else ("Konvergen" if t.get("converged") else "Maks Iter"),
            ]
            for t in trials
        ]
        draw_table(
            ["Percobaan", "Seed", "Inertia", "Iterasi", "Status"],
            trial_rows,
            [110, 85, 130, 75, 99],
        )

    # Footer on last page
    draw_text(
        MARGIN_X,
        32.0,
        f"Catatan: Label C1, C2, C3 adalah identitas cluster algoritma K-Means (bukan urutan tingkat beban kerja).  Dibuat: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        size=7.5,
        rgb=(0.45, 0.50, 0.48),
    )

    # Assemble PDF objects
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    # 1: Catalog (placeholder, replaced later)
    # 2: Pages (placeholder)
    # 3: Font F1 Helvetica
    # 4: Font F2 Helvetica-Bold
    add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    add_obj(b"")  # placeholder for /Pages
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    page_obj_ids = []
    for cmds in pages_cmds:
        stream_data = "\n".join(cmds).encode("latin-1", errors="replace")
        content_id = add_obj(
            f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("ascii")
        )
        page_obj_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_ids)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def build_export_pdf(run: ClusteringRun, analysis_name: str = "", dataset_name: str = "") -> bytes:
    """Build a PDF report for the clustering run."""
    return _build_native_pdf(run, analysis_name=analysis_name, dataset_name=dataset_name)
