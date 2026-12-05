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
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sklearn.cluster import KMeans, kmeans_plusplus
from sklearn.utils.extmath import row_norms
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR, PROJECT_ROOT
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

def _filter_results_by_schools(df: pd.DataFrame, schools: list[str] | None) -> pd.DataFrame:
    """Filter hasil clustering berdasarkan daftar nama sekolah yang dipilih."""
    if not schools or "Nama Sekolah SMA" not in df.columns:
        return df
    school_set = {str(s).strip() for s in schools if s and str(s).strip()}
    if not school_set:
        return df
    return df[df["Nama Sekolah SMA"].astype(str).str.strip().isin(school_set)].copy()


def _get_cluster_workload_names(run: ClusteringRun, df_all: pd.DataFrame) -> dict[str, str]:
    """
    Map cluster codes (C1, C2, C3) to descriptive workload names
    ordered by total average workload (mean_jam_mengajar + mean_jam_ekuivalen).
    """
    totals: dict[str, float] = {}
    summary_path = Path(run.result_path) / "summary.json"
    if summary_path.exists():
        try:
            with open(summary_path, "r", encoding="utf-8") as f:
                summary = json.load(f)
            for label, st in (summary.get("cluster_stats") or {}).items():
                jm = float(st.get("mean_jam_mengajar") or 0.0)
                je = float(st.get("mean_jam_ekuivalen") or 0.0)
                totals[str(label)] = jm + je
        except Exception:
            totals = {}

    if not totals and not df_all.empty and "cluster_label" in df_all.columns:
        for label, grp in df_all.groupby("cluster_label"):
            jm = pd.to_numeric(grp.get("Jumlah Jam Mengajar/Minggu"), errors="coerce").mean()
            je = pd.to_numeric(grp.get("Jam Ekuivalen Tugas Tambahan"), errors="coerce").mean()
            totals[str(label)] = (0.0 if pd.isna(jm) else float(jm)) + (0.0 if pd.isna(je) else float(je))

    if not totals:
        return {}

    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    tier_names = ["Beban Kerja Tinggi", "Beban Kerja Sedang", "Beban Kerja Rendah"]
    mapping: dict[str, str] = {}
    for idx, (label, _) in enumerate(ranked):
        mapping[label] = tier_names[idx] if idx < len(tier_names) else label
    return mapping


def _prepare_export_dataframe(run: ClusteringRun, schools: list[str] | None) -> pd.DataFrame:
    """
    Build a standardized 6-column DataFrame for both Excel and PDF exports:
    No, Nama Guru, Sekolah, Jam Mengajar, Jam Ekuivalen, Cluster (descriptive name).
    """
    df_all = _run_results_csv(run)
    cluster_names = _get_cluster_workload_names(run, df_all)
    df_filtered = _filter_results_by_schools(df_all, schools)

    rows: list[dict[str, Any]] = []
    for idx, (_, row) in enumerate(df_filtered.iterrows(), start=1):
        jam_m = row.get("Jumlah Jam Mengajar/Minggu")
        jam_e = row.get("Jam Ekuivalen Tugas Tambahan")
        raw_cluster = str(row.get("cluster_label") or "-")
        rows.append(
            {
                "No": idx,
                "Nama Guru": str(row.get("Nama Guru SMA") or "-"),
                "Sekolah": str(row.get("Nama Sekolah SMA") or "-"),
                "Jam Mengajar": round(float(jam_m), 1) if pd.notna(jam_m) else None,
                "Jam Ekuivalen": round(float(jam_e), 2) if pd.notna(jam_e) else None,
                "Cluster": cluster_names.get(raw_cluster, raw_cluster),
            }
        )

    return pd.DataFrame(rows, columns=["No", "Nama Guru", "Sekolah", "Jam Mengajar", "Jam Ekuivalen", "Cluster"])


def build_export_excel(run: ClusteringRun, schools: list[str] | None = None) -> bytes:
    """
    Build an Excel export containing only the 6 standardized columns
    for the filtered teacher clustering results.
    """
    buf = BytesIO()
    df_export = _prepare_export_dataframe(run, schools)

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_export.to_excel(writer, sheet_name="Data Guru", index=False)

    buf.seek(0)
    return buf.read()


# ─────────────────────── export: PDF ────────────────────────────

_DEFAULT_KOP_LINES = [
    "PEMERINTAH PROVINSI SUMATERA BARAT",
    "DINAS PENDIDIKAN CABANG DINAS PENDIDIKAN WILAYAH I",
    "(KOTA BUKITTINGGI, PADANG PANJANG DAN KABUPATEN AGAM)",
    "Jl. Ahmad Karim No. 12, Kelurahan Benteng Pasar Atas, Kecamatan Guguk Panjang, Kota Bukittinggi, KODE POS 26113",
    "Telp (0752 ) 6483353 Email : cabdin1@sumbarprov.go.id",
    "website : https://cabdinpendidikanwil1sumbar.com",
]


def _load_template_kop_surat() -> tuple[bytes | None, list[str]]:
    """
    Extract logo image bytes and letterhead text lines from Template.docx.
    Falls back to default letterhead text if Template.docx is unavailable.
    """
    template_path = PROJECT_ROOT / "Template.docx"
    if not template_path.exists():
        return None, list(_DEFAULT_KOP_LINES)

    logo_bytes: bytes | None = None
    lines: list[str] = []
    try:
        with zipfile.ZipFile(template_path, "r") as zf:
            if "word/media/image1.png" in zf.namelist():
                logo_bytes = zf.read("word/media/image1.png")
            if "word/document.xml" in zf.namelist():
                root = ET.fromstring(zf.read("word/document.xml"))
                ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
                body = root.find("w:body", ns)
                if body is not None:
                    for p in body.findall("w:p", ns):
                        # Collect only actual text nodes (<w:t>) so drawingML offsets are excluded
                        parts = [t.text for t in p.findall(".//w:t", ns) if t.text]
                        txt = "".join(parts).strip()
                        if txt:
                            lines.append(txt)
    except Exception:
        return logo_bytes, list(_DEFAULT_KOP_LINES)

    return logo_bytes, (lines if len(lines) >= 3 else list(_DEFAULT_KOP_LINES))


def _build_pdf_with_template(
    run: ClusteringRun,
    analysis_name: str,
    dataset_name: str,
    schools: list[str] | None = None,
) -> bytes:
    """
    Generate a PDF report using the letterhead (kop surat) from Template.docx,
    followed by the filtered teacher clustering results table.
    """
    df_export = _prepare_export_dataframe(run, schools)
    logo_bytes, kop_lines = _load_template_kop_surat()

    buf = BytesIO()
    margin_x = 48.0
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=margin_x,
        rightMargin=margin_x,
        topMargin=32.0,
        bottomMargin=44.0,
        title="Daftar Hasil Clustering Guru",
    )

    page_w, _ = A4
    content_w = page_w - 2 * margin_x  # ~499.27 pt

    # Letterhead styles matching Template.docx
    style_kop_1 = ParagraphStyle("Kop1", fontName="Helvetica-Bold", fontSize=11.5, leading=14, alignment=TA_CENTER, textColor=colors.black)
    style_kop_2 = ParagraphStyle("Kop2", fontName="Helvetica-Bold", fontSize=12.5, leading=15.5, alignment=TA_CENTER, textColor=colors.black)
    style_kop_3 = ParagraphStyle("Kop3", fontName="Helvetica-Bold", fontSize=10.0, leading=13, alignment=TA_CENTER, textColor=colors.black)
    style_kop_sub = ParagraphStyle("KopSub", fontName="Helvetica-Oblique", fontSize=7.8, leading=10.5, alignment=TA_CENTER, textColor=colors.black)

    kop_text_flowables = []
    for idx, line in enumerate(kop_lines):
        safe_line = xml_escape(line)
        if idx == 0:
            kop_text_flowables.append(Paragraph(safe_line, style_kop_1))
        elif idx == 1:
            kop_text_flowables.append(Paragraph(safe_line, style_kop_2))
        elif idx == 2:
            kop_text_flowables.append(Paragraph(safe_line, style_kop_3))
        else:
            kop_text_flowables.append(Paragraph(safe_line, style_kop_sub))

    story: list[Any] = []

    # Kop surat layout: logo on the left + centered agency text on the right
    if logo_bytes:
        logo_w = 48.0
        logo_h = 54.75
        logo_img = RLImage(BytesIO(logo_bytes), width=logo_w, height=logo_h)
        text_col_w = content_w - (logo_w + 10.0)
        kop_table = Table(
            [[logo_img, kop_text_flowables]],
            colWidths=[logo_w + 10.0, text_col_w],
        )
        kop_table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (0, 0), (0, 0), "LEFT"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        story.append(kop_table)
    else:
        story.extend(kop_text_flowables)

    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="100%", thickness=2.25, color=colors.black, spaceBefore=0, spaceAfter=12))

    # Filter summary section after kop surat
    clean_schools = [str(s).strip() for s in (schools or []) if s and str(s).strip()]
    school_label = (
        "Semua Sekolah"
        if not clean_schools
        else (clean_schools[0] if len(clean_schools) == 1 else f"{len(clean_schools)} Sekolah Terpilih")
    )

    style_title = ParagraphStyle(
        "ReportTitle",
        fontName="Helvetica-Bold",
        fontSize=12.5,
        leading=16,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#24342E"),
        spaceAfter=3,
    )
    style_meta = ParagraphStyle(
        "ReportMeta",
        fontName="Helvetica",
        fontSize=8.8,
        leading=12,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#4B5B55"),
        spaceAfter=10,
    )

    story.append(Paragraph("Daftar Hasil Clustering Beban Kerja Guru", style_title))
    story.append(
        Paragraph(
            f"{xml_escape(analysis_name)} &nbsp;|&nbsp; Filter: {xml_escape(school_label)} &nbsp;|&nbsp; Total: {len(df_export)} guru",
            style_meta,
        )
    )

    if df_export.empty:
        style_empty = ParagraphStyle("Empty", fontName="Helvetica", fontSize=10, textColor=colors.HexColor("#6B7571"))
        story.append(Paragraph("Tidak ada data guru untuk sekolah yang dipilih.", style_empty))
    else:
        style_th = ParagraphStyle("TH", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=colors.white)
        style_th_c = ParagraphStyle("THC", parent=style_th, alignment=TA_CENTER)
        style_td = ParagraphStyle("TD", fontName="Helvetica", fontSize=8.2, leading=10.5, textColor=colors.HexColor("#24342E"))
        style_td_c = ParagraphStyle("TDC", parent=style_td, alignment=TA_CENTER)
        style_td_r = ParagraphStyle("TDR", parent=style_td, alignment=TA_RIGHT)

        table_data: list[list[Any]] = [
            [
                Paragraph("No", style_th_c),
                Paragraph("Nama Guru", style_th),
                Paragraph("Sekolah", style_th),
                Paragraph("Jam Mengajar", style_th_c),
                Paragraph("Jam Ekuivalen", style_th_c),
                Paragraph("Cluster", style_th_c),
            ]
        ]

        for _, row in df_export.iterrows():
            jam_m = row["Jam Mengajar"]
            jam_e = row["Jam Ekuivalen"]
            jam_m_str = f"{float(jam_m):.1f}" if pd.notna(jam_m) else "-"
            jam_e_str = f"{float(jam_e):.2f}" if pd.notna(jam_e) else "-"
            table_data.append(
                [
                    Paragraph(str(row["No"]), style_td_c),
                    Paragraph(xml_escape(str(row["Nama Guru"])), style_td),
                    Paragraph(xml_escape(str(row["Sekolah"])), style_td),
                    Paragraph(jam_m_str, style_td_r),
                    Paragraph(jam_e_str, style_td_r),
                    Paragraph(xml_escape(str(row["Cluster"])), style_td_c),
                ]
            )

        col_widths = [28, 138, 130, 56, 57, 90]
        data_table = Table(table_data, colWidths=col_widths, repeatRows=1)
        data_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#406D5A")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F7F5")]),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD6D1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(data_table)

    created_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    footer_txt = f"Teacher Workload Clustering  |  Dataset: {dataset_name or '-'}  |  Dibuat: {created_str}"

    def _draw_footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#73807A"))
        canvas.drawString(margin_x, 24.0, footer_txt)
        canvas.drawRightString(page_w - margin_x, 24.0, f"Halaman {canvas.getPageNumber()}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    buf.seek(0)
    return buf.read()


def build_export_pdf(
    run: ClusteringRun,
    analysis_name: str = "",
    dataset_name: str = "",
    schools: list[str] | None = None,
) -> bytes:
    """Build a PDF report using Template.docx letterhead followed by the filtered teacher clustering list."""
    return _build_pdf_with_template(
        run,
        analysis_name=analysis_name,
        dataset_name=dataset_name,
        schools=schools,
    )
