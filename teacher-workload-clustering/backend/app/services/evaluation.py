"""
Silhouette Score Evaluation service.

Computes per-sample silhouette values using sklearn.metrics.silhouette_samples()
and the overall silhouette_score() on the two z-score features that were fed to K-Means.

Data source: backend/results/{run_id}/cluster_results.csv
Columns required: z_jam_mengajar, z_jam_ekuivalen, cluster_label (C1/C2/C3)

Export: backend/evaluations/{eval_id}/summary.json + samples.json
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
from sklearn.metrics import silhouette_score, silhouette_samples
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.models import (
    Analysis,
    ClusteringRun,
    SilhouetteEvaluation,
    SilhouetteClusterStatistic,
    SilhouetteSampleResult,
    EvaluationStatusEnum,
)

# ─────────────────────── constants ──────────────────────────────

LABEL_TO_INT = {"C1": 0, "C2": 1, "C3": 2}
INT_TO_LABEL = {0: "C1", 1: "C2", 2: "C3"}
CLUSTER_ORDER = ["C1", "C2", "C3"]
RESULTS_DIR   = BASE_DIR / "results"
EVAL_DIR      = BASE_DIR / "evaluations"
FEATURES      = ["z_jam_mengajar", "z_jam_ekuivalen"]


def _eval_path(eval_id: int) -> Path:
    p = EVAL_DIR / str(eval_id)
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

def _load_cluster_results(run_id: int) -> pd.DataFrame:
    """Load cluster_results.csv produced by the clustering service."""
    path = RESULTS_DIR / str(run_id) / "cluster_results.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"Hasil clustering belum ditemukan untuk run {run_id}. "
            "Pastikan proses clustering telah selesai."
        )
    df = pd.read_csv(path)

    # Validate required columns
    required = FEATURES + ["cluster_label"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            f"Kolom berikut tidak ditemukan dalam cluster_results.csv: {missing}"
        )

    # Validate cluster labels
    invalid = df["cluster_label"][~df["cluster_label"].isin(LABEL_TO_INT)].unique().tolist()
    if invalid:
        raise ValueError(f"Label cluster tidak valid: {invalid}. Expected: C1, C2, C3.")

    # Validate z-score columns have no NaN
    for col in FEATURES:
        if df[col].isna().any():
            raise ValueError(f"Kolom '{col}' mengandung nilai kosong (NaN). Periksa hasil preprocessing.")

    # Validate enough unique labels
    n_unique = df["cluster_label"].nunique()
    if n_unique < 2:
        raise ValueError(
            f"Evaluasi membutuhkan minimal 2 cluster berbeda. "
            f"Ditemukan hanya {n_unique} cluster unik."
        )
    if len(df) <= n_unique:
        raise ValueError(
            f"Jumlah data ({len(df)}) harus lebih besar dari jumlah cluster ({n_unique})."
        )

    return df


# ─────────────────────── main runner ────────────────────────────

def execute_evaluation(db: Session, evaluation: SilhouetteEvaluation) -> None:
    """
    Main evaluation runner. Called from background thread.
    Updates evaluation status, persists sample results and cluster statistics,
    writes summary.json + samples.json, updates analysis.silhouette_score.
    """
    evaluation.status     = EvaluationStatusEnum.running
    evaluation.started_at = datetime.now(timezone.utc)
    db.commit()

    try:
        run: ClusteringRun = db.query(ClusteringRun).filter(
            ClusteringRun.id == evaluation.clustering_run_id
        ).first()
        if not run:
            raise ValueError(f"Clustering run {evaluation.clustering_run_id} tidak ditemukan.")

        df = _load_cluster_results(run.id)
        X = df[FEATURES].values
        labels_str = df["cluster_label"].tolist()
        labels_int = [LABEL_TO_INT[l] for l in labels_str]

        # ── Core sklearn computation ─────────────────────────────
        overall_score = float(silhouette_score(X, labels_int, metric="euclidean"))
        sample_scores = silhouette_samples(X, labels_int, metric="euclidean")

        # Sanity check: mean of samples ≈ overall (allow small floating point diff)
        mean_samples = float(np.mean(sample_scores))
        diff = abs(overall_score - mean_samples)
        if diff > 1e-4:
            raise ValueError(
                f"Inkonsistensi perhitungan: overall={overall_score:.6f} ≠ mean(samples)={mean_samples:.6f} "
                f"(selisih={diff:.6f})"
            )

        # ── Persist sample results ───────────────────────────────
        # Delete any old sample results (re-run case)
        db.query(SilhouetteSampleResult).filter(
            SilhouetteSampleResult.evaluation_id == evaluation.id
        ).delete()
        db.query(SilhouetteClusterStatistic).filter(
            SilhouetteClusterStatistic.evaluation_id == evaluation.id
        ).delete()
        db.flush()

        # Resolve optional name columns
        nama_guru_col    = "Nama Guru SMA" if "Nama Guru SMA" in df.columns else None
        nama_sekolah_col = "Nama Sekolah SMA" if "Nama Sekolah SMA" in df.columns else None

        sample_rows = []
        for i, (score_val, label) in enumerate(zip(sample_scores, labels_str)):
            row = df.iloc[i]
            sample_rows.append(SilhouetteSampleResult(
                evaluation_id    = evaluation.id,
                row_index        = i,
                nama_guru        = str(row[nama_guru_col]) if nama_guru_col else None,
                nama_sekolah     = str(row[nama_sekolah_col]) if nama_sekolah_col else None,
                cluster_label    = label,
                z_jam_mengajar   = _safe(row["z_jam_mengajar"]),
                z_jam_ekuivalen  = _safe(row["z_jam_ekuivalen"]),
                silhouette_value = float(score_val),
            ))
        db.bulk_save_objects(sample_rows)

        # ── Per-cluster statistics ───────────────────────────────
        cluster_stats = []
        scores_arr = np.array(sample_scores)
        labels_arr = np.array(labels_str)

        for lbl in CLUSTER_ORDER:
            mask  = labels_arr == lbl
            if not mask.any():
                continue
            vals  = scores_arr[mask]
            stat  = SilhouetteClusterStatistic(
                evaluation_id = evaluation.id,
                cluster_label = lbl,
                member_count  = int(mask.sum()),
                score_mean    = float(np.mean(vals)),
                score_min     = float(np.min(vals)),
                score_max     = float(np.max(vals)),
            )
            cluster_stats.append(stat)
        db.bulk_save_objects(cluster_stats)

        # ── Update evaluation record ─────────────────────────────
        evaluation.score_overall = overall_score
        evaluation.score_min     = float(np.min(sample_scores))
        evaluation.score_max     = float(np.max(sample_scores))
        evaluation.n_negative    = int(np.sum(scores_arr < 0))
        evaluation.n_evaluated   = len(df)
        evaluation.n_clusters    = int(df["cluster_label"].nunique())
        evaluation.metric        = "euclidean"
        evaluation.status        = EvaluationStatusEnum.completed
        evaluation.completed_at  = datetime.now(timezone.utc)

        # ── Update analysis.silhouette_score for Dashboard ───────
        if run.analysis_id:
            analysis = db.query(Analysis).filter(Analysis.id == run.analysis_id).first()
            if analysis:
                analysis.silhouette_score = overall_score

        db.commit()

        # ── Persist JSON files ───────────────────────────────────
        eval_dir = _eval_path(evaluation.id)

        # summary.json
        cluster_summary = []
        for lbl in CLUSTER_ORDER:
            mask = labels_arr == lbl
            if mask.any():
                vals = scores_arr[mask]
                cluster_summary.append({
                    "cluster_label": lbl,
                    "member_count": int(mask.sum()),
                    "score_mean": _safe(float(np.mean(vals))),
                    "score_min": _safe(float(np.min(vals))),
                    "score_max": _safe(float(np.max(vals))),
                })

        summary_data = {
            "evaluation_id": evaluation.id,
            "clustering_run_id": run.id,
            "analysis_id": run.analysis_id,
            "score_overall": _safe(overall_score),
            "score_min": _safe(float(np.min(sample_scores))),
            "score_max": _safe(float(np.max(sample_scores))),
            "n_negative": int(np.sum(scores_arr < 0)),
            "n_evaluated": len(df),
            "n_clusters": df["cluster_label"].nunique(),
            "metric": "euclidean",
            "cluster_statistics": cluster_summary,
            "completed_at": evaluation.completed_at.isoformat() if evaluation.completed_at else None,
        }
        with open(eval_dir / "summary.json", "w", encoding="utf-8") as f:
            json.dump(summary_data, f, ensure_ascii=False, indent=2)

        # samples.json
        samples_data = []
        for i, (score_val, label) in enumerate(zip(sample_scores, labels_str)):
            row = df.iloc[i]
            samples_data.append({
                "row_index": i,
                "nama_guru": str(row[nama_guru_col]) if nama_guru_col else None,
                "nama_sekolah": str(row[nama_sekolah_col]) if nama_sekolah_col else None,
                "cluster_label": label,
                "z_jam_mengajar": _safe(row["z_jam_mengajar"]),
                "z_jam_ekuivalen": _safe(row["z_jam_ekuivalen"]),
                "silhouette_value": _safe(float(score_val)),
            })
        with open(eval_dir / "samples.json", "w", encoding="utf-8") as f:
            json.dump(samples_data, f, ensure_ascii=False, indent=2)

        evaluation.result_path = str(eval_dir)
        db.commit()

    except Exception as exc:
        db.rollback()
        try:
            evaluation.status        = EvaluationStatusEnum.failed
            evaluation.error_message = str(exc)[:2000]
            evaluation.completed_at  = datetime.now(timezone.utc)
            db.commit()
        except Exception:
            pass
        raise


# ─────────────────────── plot data ──────────────────────────────

def get_silhouette_plot_data(db: Session, evaluation: SilhouetteEvaluation) -> dict:
    """
    Returns grouped, sorted silhouette data for the custom SVG plot.
    Groups: C1, C2, C3 — each sorted ascending by silhouette_value.
    """
    samples = (
        db.query(SilhouetteSampleResult)
        .filter(SilhouetteSampleResult.evaluation_id == evaluation.id)
        .order_by(SilhouetteSampleResult.cluster_label, SilhouetteSampleResult.silhouette_value)
        .all()
    )

    groups = {}
    for lbl in CLUSTER_ORDER:
        groups[lbl] = []

    for s in samples:
        if s.cluster_label in groups:
            groups[s.cluster_label].append({
                "row_index": s.row_index,
                "nama_guru": s.nama_guru,
                "nama_sekolah": s.nama_sekolah,
                "cluster_label": s.cluster_label,
                "z_jam_mengajar": s.z_jam_mengajar,
                "z_jam_ekuivalen": s.z_jam_ekuivalen,
                "silhouette_value": s.silhouette_value,
            })

    return {
        "overall_score": evaluation.score_overall,
        "groups": groups,
        "total_samples": sum(len(v) for v in groups.values()),
    }


# ─────────────────────── interpretation ─────────────────────────

def get_interpretation(db: Session, evaluation: SilhouetteEvaluation) -> dict:
    """
    Generate auto-text interpretation based on actual evaluation values.
    Returns a dict of text sections.
    """
    score = evaluation.score_overall
    n_neg = evaluation.n_negative or 0
    n_total = evaluation.n_evaluated or 0
    pct_neg = round(100 * n_neg / n_total, 1) if n_total > 0 else 0

    # Overall quality
    if score is None:
        overall_quality = "Evaluasi belum selesai."
        overall_detail  = "-"
    elif score >= 0.71:
        overall_quality = "Sangat Baik"
        overall_detail  = (
            f"Nilai Silhouette Score keseluruhan sebesar {score:.4f} menunjukkan bahwa "
            "pemisahan antar cluster sangat baik. Data dalam setiap cluster sangat kohesif "
            "dan terpisah dengan jelas dari cluster lain."
        )
    elif score >= 0.51:
        overall_quality = "Baik"
        overall_detail  = (
            f"Nilai Silhouette Score keseluruhan sebesar {score:.4f} menunjukkan bahwa "
            "pemisahan antar cluster cukup baik. Sebagian besar data ditempatkan pada "
            "cluster yang sesuai dengan karakteristik beban kerjanya."
        )
    elif score >= 0.26:
        overall_quality = "Cukup"
        overall_detail  = (
            f"Nilai Silhouette Score keseluruhan sebesar {score:.4f} menunjukkan struktur "
            "cluster yang lemah namun masih dapat diidentifikasi. Terdapat beberapa data "
            "yang berada di area perbatasan antara dua cluster."
        )
    else:
        overall_quality = "Rendah"
        overall_detail  = (
            f"Nilai Silhouette Score keseluruhan sebesar {score:.4f} menunjukkan bahwa "
            "pembagian cluster kurang optimal. Banyak data yang mungkin lebih cocok "
            "ditempatkan di cluster lain."
        )

    # Negative data
    if n_neg == 0:
        negative_text = (
            "Tidak ada data guru yang memiliki nilai Silhouette negatif. "
            "Seluruh data ditempatkan pada cluster yang paling sesuai."
        )
    elif pct_neg < 10:
        negative_text = (
            f"Terdapat {n_neg} data guru ({pct_neg}%) dengan nilai Silhouette negatif, "
            "yang mengindikasikan penempatan di cluster yang kurang sesuai. "
            "Jumlah ini relatif kecil dan tidak mempengaruhi kualitas clustering secara signifikan."
        )
    elif pct_neg < 25:
        negative_text = (
            f"Terdapat {n_neg} data guru ({pct_neg}%) dengan nilai Silhouette negatif. "
            "Perlu diperhatikan bahwa data-data ini berada lebih dekat ke cluster lain "
            "dibandingkan cluster yang saat ini ditempatinya."
        )
    else:
        negative_text = (
            f"Terdapat {n_neg} data guru ({pct_neg}%) dengan nilai Silhouette negatif, "
            "yang cukup signifikan. Hal ini menunjukkan bahwa sebagian besar data berada "
            "di area yang ambigu antara dua atau lebih cluster."
        )

    # Cluster comparison
    stats = (
        db.query(SilhouetteClusterStatistic)
        .filter(SilhouetteClusterStatistic.evaluation_id == evaluation.id)
        .all()
    )
    stat_map = {s.cluster_label: s for s in stats}

    cluster_lines = []
    for lbl in CLUSTER_ORDER:
        s = stat_map.get(lbl)
        if s:
            cluster_lines.append(
                f"• Cluster {lbl}: {s.member_count} anggota, rata-rata Silhouette = {s.score_mean:.4f} "
                f"(min: {s.score_min:.4f}, maks: {s.score_max:.4f})"
            )
    cluster_comparison = "\n".join(cluster_lines) if cluster_lines else "-"

    # Method explanation
    method_text = (
        "Silhouette Score dihitung menggunakan metrik jarak Euclidean dengan fungsi "
        "sklearn.metrics.silhouette_score() dan silhouette_samples() dari library scikit-learn. "
        f"Evaluasi menggunakan dua variabel: z_jam_mengajar dan z_jam_ekuivalen "
        f"yang telah distandardisasi (Z-Score) sebagai input K-Means."
    )

    return {
        "overall_quality": overall_quality,
        "overall_detail": overall_detail,
        "negative_text": negative_text,
        "cluster_comparison": cluster_comparison,
        "method_text": method_text,
        "score_overall": score,
        "n_negative": n_neg,
        "pct_negative": pct_neg,
        "n_evaluated": n_total,
    }


# ─────────────────────── export ─────────────────────────────────

def build_export_excel(db: Session, evaluation: SilhouetteEvaluation) -> BytesIO:
    """Generate Excel export with 5 sheets."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()

    PRIMARY   = "FF24342E"
    HEADER_FG = "FFFFFFFF"
    C1_COLOR  = "FF406D5A"
    C2_COLOR  = "FFF7DA88"
    C3_COLOR  = "FF84B39A"

    def _header_style(ws, row_num: int, columns: list[str]):
        for col_idx, col_name in enumerate(columns, start=1):
            cell = ws.cell(row=row_num, column=col_idx, value=col_name)
            cell.font      = Font(bold=True, color=HEADER_FG, size=11)
            cell.fill      = PatternFill("solid", fgColor=PRIMARY)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def _auto_width(ws):
        for col in ws.columns:
            max_len = 0
            for cell in col:
                try:
                    max_len = max(max_len, len(str(cell.value or "")))
                except Exception:
                    pass
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 4, 50)

    # ── Sheet 1: Ringkasan Evaluasi ─────────────────────────────
    ws1 = wb.active
    ws1.title = "Ringkasan_Evaluasi"
    rows1 = [
        ["Informasi", "Nilai"],
        ["ID Evaluasi", evaluation.id],
        ["ID Clustering Run", evaluation.clustering_run_id],
        ["Status", evaluation.status.value if evaluation.status else "-"],
        ["Silhouette Score (Keseluruhan)", round(evaluation.score_overall, 6) if evaluation.score_overall else "-"],
        ["Silhouette Score (Minimum)", round(evaluation.score_min, 6) if evaluation.score_min else "-"],
        ["Silhouette Score (Maksimum)", round(evaluation.score_max, 6) if evaluation.score_max else "-"],
        ["Jumlah Data Dievaluasi", evaluation.n_evaluated],
        ["Jumlah Cluster", evaluation.n_clusters],
        ["Jumlah Nilai Negatif", evaluation.n_negative],
        ["Metrik Jarak", evaluation.metric],
        ["Tanggal Evaluasi", evaluation.completed_at.strftime("%Y-%m-%d %H:%M:%S") if evaluation.completed_at else "-"],
    ]
    _header_style(ws1, 1, ["Informasi", "Nilai"])
    for r_idx, row_data in enumerate(rows1[1:], start=2):
        for c_idx, val in enumerate(row_data, start=1):
            ws1.cell(row=r_idx, column=c_idx, value=val)
    _auto_width(ws1)

    # ── Sheet 2: Rata-Rata per Cluster ──────────────────────────
    ws2 = wb.create_sheet("Rata_Rata_Cluster")
    headers2 = ["Cluster", "Jumlah Anggota", "Rata-rata Silhouette", "Minimum", "Maksimum"]
    _header_style(ws2, 1, headers2)
    stats = (
        db.query(SilhouetteClusterStatistic)
        .filter(SilhouetteClusterStatistic.evaluation_id == evaluation.id)
        .all()
    )
    stat_map = {s.cluster_label: s for s in stats}
    for r_idx, lbl in enumerate(CLUSTER_ORDER, start=2):
        s = stat_map.get(lbl)
        if s:
            ws2.cell(row=r_idx, column=1, value=lbl)
            ws2.cell(row=r_idx, column=2, value=s.member_count)
            ws2.cell(row=r_idx, column=3, value=round(s.score_mean, 6) if s.score_mean is not None else None)
            ws2.cell(row=r_idx, column=4, value=round(s.score_min, 6) if s.score_min is not None else None)
            ws2.cell(row=r_idx, column=5, value=round(s.score_max, 6) if s.score_max is not None else None)
    _auto_width(ws2)

    # ── Sheet 3: Hasil Silhouette per Guru ──────────────────────
    ws3 = wb.create_sheet("Hasil_Silhouette")
    headers3 = ["No", "Nama Guru SMA", "Nama Sekolah SMA", "Cluster", "Z Jam Mengajar", "Z Jam Ekuivalen", "Silhouette Score", "Keterangan"]
    _header_style(ws3, 1, headers3)
    samples = (
        db.query(SilhouetteSampleResult)
        .filter(SilhouetteSampleResult.evaluation_id == evaluation.id)
        .order_by(SilhouetteSampleResult.row_index)
        .all()
    )
    for r_idx, s in enumerate(samples, start=2):
        val = s.silhouette_value
        if val < 0:
            ket = "Indikasi penempatan kurang sesuai"
        elif val < 0.25:
            ket = "Mendekati batas antarcluster"
        else:
            ket = "Sesuai dengan cluster saat ini"
        ws3.cell(row=r_idx, column=1, value=s.row_index + 1)
        ws3.cell(row=r_idx, column=2, value=s.nama_guru)
        ws3.cell(row=r_idx, column=3, value=s.nama_sekolah)
        ws3.cell(row=r_idx, column=4, value=s.cluster_label)
        ws3.cell(row=r_idx, column=5, value=round(s.z_jam_mengajar, 6) if s.z_jam_mengajar is not None else None)
        ws3.cell(row=r_idx, column=6, value=round(s.z_jam_ekuivalen, 6) if s.z_jam_ekuivalen is not None else None)
        ws3.cell(row=r_idx, column=7, value=round(val, 6))
        ws3.cell(row=r_idx, column=8, value=ket)
    _auto_width(ws3)

    # ── Sheet 4: Distribusi per Cluster ─────────────────────────
    ws4 = wb.create_sheet("Distribusi_Cluster")
    _header_style(ws4, 1, ["Cluster", "Jumlah Anggota", "Persentase (%)"])
    total_n = sum(s.member_count for s in stats)
    for r_idx, lbl in enumerate(CLUSTER_ORDER, start=2):
        s = stat_map.get(lbl)
        if s:
            pct = round(100 * s.member_count / total_n, 2) if total_n else 0
            ws4.cell(row=r_idx, column=1, value=lbl)
            ws4.cell(row=r_idx, column=2, value=s.member_count)
            ws4.cell(row=r_idx, column=3, value=pct)
    _auto_width(ws4)

    # ── Sheet 5: Konfigurasi Evaluasi ───────────────────────────
    ws5 = wb.create_sheet("Konfigurasi_Evaluasi")
    _header_style(ws5, 1, ["Parameter", "Nilai"])
    config_rows = [
        ["Variabel 1", "z_jam_mengajar"],
        ["Variabel 2", "z_jam_ekuivalen"],
        ["Jumlah Cluster", 3],
        ["Label Cluster", "C1, C2, C3"],
        ["Metode Evaluasi", "Silhouette Score"],
        ["Metrik Jarak", "Euclidean"],
        ["Library", "scikit-learn"],
        ["Fungsi", "sklearn.metrics.silhouette_score() + silhouette_samples()"],
    ]
    for r_idx, row_data in enumerate(config_rows, start=2):
        for c_idx, val in enumerate(row_data, start=1):
            ws5.cell(row=r_idx, column=c_idx, value=val)
    _auto_width(ws5)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def build_export_pdf(db: Session, evaluation: SilhouetteEvaluation) -> BytesIO:
    """Generate PDF export (PDF 1.4 native — no external library)."""
    score = evaluation.score_overall
    n_neg = evaluation.n_negative or 0
    n_total = evaluation.n_evaluated or 0
    pct_neg = round(100 * n_neg / n_total, 1) if n_total > 0 else 0

    if score and score >= 0.71:
        quality = "Sangat Baik"
    elif score and score >= 0.51:
        quality = "Baik"
    elif score and score >= 0.26:
        quality = "Cukup"
    else:
        quality = "Rendah"

    stats = (
        db.query(SilhouetteClusterStatistic)
        .filter(SilhouetteClusterStatistic.evaluation_id == evaluation.id)
        .all()
    )
    stat_map = {s.cluster_label: s for s in stats}

    def _pdf_escape(text: str) -> str:
        return str(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objects: list[bytes] = []
    offsets: list[int] = []

    def add_obj(content: str) -> int:
        idx = len(objects) + 1
        offsets.append(None)  # placeholder
        objects.append(content.encode("latin-1", errors="replace"))
        return idx

    catalog_id  = add_obj("<< /Type /Catalog /Pages 2 0 R >>")
    pages_id    = 2  # will be set
    font_id     = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    font_bold_id = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    date_str = evaluation.completed_at.strftime("%Y-%m-%d %H:%M:%S") if evaluation.completed_at else "-"
    score_str = f"{score:.4f}" if score is not None else "-"

    lines = [
        "BT",
        f"/F2 16 Tf",
        "50 780 Td",
        f"(Laporan Evaluasi Silhouette Score) Tj",
        "ET",
        "BT /F1 11 Tf 50 750 Td",
        f"(ID Evaluasi       : {_pdf_escape(str(evaluation.id))}) Tj",
        "ET",
        "BT /F1 11 Tf 50 735 Td",
        f"(Clustering Run ID : {_pdf_escape(str(evaluation.clustering_run_id))}) Tj",
        "ET",
        "BT /F1 11 Tf 50 720 Td",
        f"(Tanggal Evaluasi  : {_pdf_escape(date_str)}) Tj",
        "ET",
        "BT /F1 11 Tf 50 705 Td",
        f"(Jumlah Data       : {_pdf_escape(str(n_total))} guru) Tj",
        "ET",
        "BT /F1 11 Tf 50 690 Td",
        f"(Jumlah Cluster    : 3 (C1, C2, C3)) Tj",
        "ET",
        "BT /F2 13 Tf 50 665 Td",
        f"(Hasil Evaluasi) Tj",
        "ET",
        "BT /F1 11 Tf 50 648 Td",
        f"(Silhouette Score (Keseluruhan) : {_pdf_escape(score_str)}) Tj",
        "ET",
        "BT /F1 11 Tf 50 633 Td",
        f"(Kualitas Clustering           : {_pdf_escape(quality)}) Tj",
        "ET",
        "BT /F1 11 Tf 50 618 Td",
        f"(Silhouette Minimum            : {_pdf_escape(f'{evaluation.score_min:.4f}' if evaluation.score_min is not None else '-')}) Tj",
        "ET",
        "BT /F1 11 Tf 50 603 Td",
        f"(Silhouette Maksimum           : {_pdf_escape(f'{evaluation.score_max:.4f}' if evaluation.score_max is not None else '-')}) Tj",
        "ET",
        "BT /F1 11 Tf 50 588 Td",
        f"(Data Nilai Negatif            : {_pdf_escape(str(n_neg))} guru ({_pdf_escape(str(pct_neg))}%)) Tj",
        "ET",
        "BT /F2 13 Tf 50 563 Td",
        f"(Statistik per Cluster) Tj",
        "ET",
    ]

    y = 546
    for lbl in CLUSTER_ORDER:
        s = stat_map.get(lbl)
        if s:
            lines += [
                f"BT /F1 11 Tf 50 {y} Td",
                f"(Cluster {_pdf_escape(lbl)}: {_pdf_escape(str(s.member_count))} anggota — rata-rata: {_pdf_escape(f'{s.score_mean:.4f}' if s.score_mean is not None else '-')} (min: {_pdf_escape(f'{s.score_min:.4f}' if s.score_min is not None else '-')}, maks: {_pdf_escape(f'{s.score_max:.4f}' if s.score_max is not None else '-')})) Tj",
                "ET",
            ]
            y -= 15

    lines += [
        f"BT /F2 13 Tf 50 {y - 15} Td",
        "(Konfigurasi Evaluasi) Tj",
        "ET",
        f"BT /F1 11 Tf 50 {y - 32} Td",
        "(Variabel   : z_jam_mengajar, z_jam_ekuivalen) Tj",
        "ET",
        f"BT /F1 11 Tf 50 {y - 47} Td",
        "(Metrik     : Euclidean) Tj",
        "ET",
        f"BT /F1 11 Tf 50 {y - 62} Td",
        "(Library    : scikit-learn — silhouette_score() + silhouette_samples()) Tj",
        "ET",
    ]

    stream_content = "\n".join(lines)
    stream_bytes   = stream_content.encode("latin-1", errors="replace")
    stream_len     = len(stream_bytes)

    page_content_id = add_obj(
        f"<< /Length {stream_len} >>\nstream\n{stream_content}\nendstream"
    )

    # Pages dict
    pages_obj = (
        f"<< /Type /Pages /Kids [{len(objects) + 1} 0 R] /Count 1 "
        f"/MediaBox [0 0 612 792] >>"
    )
    pages_id_actual = add_obj(pages_obj)

    # Font resources
    resources = (
        f"<< /Font << /F1 {font_id} 0 R /F2 {font_bold_id} 0 R >> >>"
    )
    page_obj = (
        f"<< /Type /Page /Parent {pages_id_actual} 0 R "
        f"/Resources {resources} "
        f"/Contents {page_content_id} 0 R >>"
    )
    page_id = add_obj(page_obj)

    # Update pages kids
    objects[pages_id_actual - 1] = (
        f"<< /Type /Pages /Kids [{page_id} 0 R] /Count 1 "
        f"/MediaBox [0 0 612 792] >>"
    ).encode("latin-1", errors="replace")

    # Build PDF
    buf = BytesIO()
    buf.write(b"%PDF-1.4\n")

    real_offsets: list[int] = []
    for idx, obj_bytes in enumerate(objects):
        real_offsets.append(buf.tell())
        buf.write(f"{idx + 1} 0 obj\n".encode())
        buf.write(obj_bytes)
        buf.write(b"\nendobj\n")

    xref_offset = buf.tell()
    n_objects   = len(objects)
    buf.write(f"xref\n0 {n_objects + 1}\n".encode())
    buf.write(b"0000000000 65535 f \n")
    for off in real_offsets:
        buf.write(f"{off:010d} 00000 n \n".encode())

    buf.write(
        f"trailer\n<< /Size {n_objects + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode()
    )

    buf.seek(0)
    return buf
