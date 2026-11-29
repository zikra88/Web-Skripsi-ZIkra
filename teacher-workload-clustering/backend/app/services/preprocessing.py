"""
Core preprocessing service — executes each of the 7 steps
and persists results to disk + DB.

Steps:
  1. validate     — column check, dtype, nulls
  2. clean        — missing value handling, deduplication
  3. normalize    — jabatan normalisation + alias mapping
  4. equivalence  — jam ekuivalen calculation from role_references
  5. outlier      — IQR flagging (no removal)
  6. transform    — sqrt transformation
  7. standardize  — z-score via StandardScaler
"""

from __future__ import annotations

import json
import math
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.models import (
    Analysis,
    AnalysisPreprocessingStep,
    AnalysisStatusEnum,
    Dataset,
    PreprocessingStepEnum,
    RoleAlias,
    RoleReference,
    StepStatusEnum,
)


# ─────────────────────── constants ───────────────────────────────

REQUIRED_COLUMNS = [
    "Nama Guru SMA",
    "Nama Sekolah SMA",
    "Jumlah Jam Mengajar/Minggu",
    "Jabatan Tambahan",
]

COL_JAM    = "Jumlah Jam Mengajar/Minggu"
COL_JABATAN = "Jabatan Tambahan"
COL_NAMA   = "Nama Guru SMA"
COL_SEKOLAH = "Nama Sekolah SMA"

# Default normalization map — seed data for first run
DEFAULT_ALIAS_MAP: dict[str, str] = {
    "walas":                                      "Wali Kelas",
    "wali kelas":                                 "Wali Kelas",
    "walikelas":                                  "Wali Kelas",
    "wk":                                         "Wali Kelas",
    "kepsek":                                     "Kepala Sekolah",
    "kepala sekolah":                             "Kepala Sekolah",
    "kepala sma":                                 "Kepala Sekolah",
    "wakasek":                                    "Wakil Kepala Sekolah",
    "wakasek kesiswaan":                          "Wakil Kepala Sekolah",
    "wakil kesiswaan":                            "Wakil Kepala Sekolah",
    "wakil kepala sekolah":                       "Wakil Kepala Sekolah",
    "wakil kepala sekolah bidang kesiswaan":      "Wakil Kepala Sekolah",
    "wakasek kurikulum":                          "Wakil Kepala Sekolah Bidang Kurikulum",
    "wakil kepala sekolah bidang kurikulum":      "Wakil Kepala Sekolah Bidang Kurikulum",
    "wakasek sarana":                             "Wakil Kepala Sekolah Bidang Sarana",
    "wakasek humas":                              "Wakil Kepala Sekolah Bidang Humas",
    "pembina":                                    "Pembina Ekskul",
    "pembina ekskul":                             "Pembina Ekskul",
    "pembina ekstrakurikuler":                    "Pembina Ekskul",
    "pembina osis":                               "Pembina OSIS",
    "koordinator projek":                         "Koordinator Projek",
    "koordinator project":                        "Koordinator Projek",
    "koord. projek":                              "Koordinator Projek",
    "koord projek":                               "Koordinator Projek",
    "koordinator p5":                             "Koordinator Projek",
    "kepala laboratorium":                        "Kepala Laboratorium",
    "kepala lab":                                 "Kepala Laboratorium",
    "kabeng":                                     "Kepala Laboratorium",
    "kepala perpustakaan":                        "Kepala Perpustakaan",
    "kepala tata usaha":                          "Kepala Tata Usaha",
    "bendahara":                                  "Bendahara",
    "operator sekolah":                           "Operator Sekolah",
    "tidak ada":                                  "Tidak Ada Jabatan Tambahan",
    "tidak ada jabatan":                          "Tidak Ada Jabatan Tambahan",
    "tidak ada jabatan tambahan":                 "Tidak Ada Jabatan Tambahan",
    "-":                                          "Tidak Ada Jabatan Tambahan",
    "":                                           "Tidak Ada Jabatan Tambahan",
}

JABATAN_SEPARATORS = re.compile(r"[+,;/\n]|\bdan\b", re.IGNORECASE)


# ─────────────────────── helpers ─────────────────────────────────

def _processed_dir(analysis_id: int) -> Path:
    path = Path(BASE_DIR) / "processed" / str(analysis_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _step_path(analysis_id: int, step: str) -> Path:
    return _processed_dir(analysis_id) / f"{step}.csv"


def _safe_json(obj) -> Any:
    """Recursively convert numpy/pandas types to JSON-safe Python."""
    if isinstance(obj, dict):
        return {k: _safe_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_safe_json(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if math.isnan(v) or math.isinf(v) else v
    if isinstance(obj, (np.ndarray,)):
        return [_safe_json(x) for x in obj.tolist()]
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    if obj is pd.NA:
        return None
    return obj


def _upsert_step(
    db: Session,
    analysis_id: int,
    step: PreprocessingStepEnum,
    status: StepStatusEnum,
    summary: Optional[dict] = None,
    result_file: Optional[str] = None,
    rows_in: Optional[int] = None,
    rows_out: Optional[int] = None,
    error_msg: Optional[str] = None,
) -> AnalysisPreprocessingStep:
    rec = (
        db.query(AnalysisPreprocessingStep)
        .filter_by(analysis_id=analysis_id, step=step)
        .first()
    )
    now = datetime.now(timezone.utc)
    if rec is None:
        rec = AnalysisPreprocessingStep(
            analysis_id=analysis_id,
            step=step,
            started_at=now if status == StepStatusEnum.running else None,
        )
        db.add(rec)

    rec.status = status
    if status == StepStatusEnum.running and not rec.started_at:
        rec.started_at = now
    if status in (StepStatusEnum.completed, StepStatusEnum.failed, StepStatusEnum.needs_review):
        rec.completed_at = now

    if summary is not None:
        rec.summary_json = json.dumps(_safe_json(summary))
    if result_file is not None:
        rec.result_file = result_file
    if rows_in is not None:
        rec.rows_in = rows_in
    if rows_out is not None:
        rec.rows_out = rows_out
    if error_msg is not None:
        rec.error_message = error_msg

    db.commit()
    db.refresh(rec)
    return rec


def _load_dataset(db: Session, analysis: Analysis) -> pd.DataFrame:
    """Read the Excel file associated with an analysis."""
    dataset: Dataset = db.query(Dataset).filter(Dataset.id == analysis.dataset_id).first()
    if not dataset:
        raise ValueError("Dataset tidak ditemukan.")
    file_path = Path(dataset.file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"File dataset tidak ditemukan: {file_path}")

    sheet_name = 0
    if dataset.notes:
        try:
            meta_part = dataset.notes.split("|")[0]
            meta = json.loads(meta_part)
            sheet_name = meta.get("sheet_name", 0)
        except Exception:
            pass

    suffix = file_path.suffix.lower()
    engine = "xlrd" if suffix == ".xls" else "openpyxl"
    df = pd.read_excel(file_path, sheet_name=sheet_name, engine=engine, dtype=str)
    # Strip whitespace from column names
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _normalize_col(col: str) -> str:
    return col.strip().lower()


def _find_col(df: pd.DataFrame, target: str) -> Optional[str]:
    """Case-insensitive column finder."""
    tgt = _normalize_col(target)
    for c in df.columns:
        if _normalize_col(c) == tgt:
            return c
    return None


def _build_alias_map(db: Session) -> dict[str, str]:
    """
    Merge DEFAULT_ALIAS_MAP with active RoleAlias records from DB.
    DB entries take precedence.
    """
    merged = dict(DEFAULT_ALIAS_MAP)
    aliases = db.query(RoleAlias).filter(RoleAlias.is_active == True).all()
    for a in aliases:
        merged[_normalize_col(a.alias)] = a.canonical
    return merged


def _split_jabatan(raw: str) -> list[str]:
    """Split a jabatan string on common separators."""
    parts = JABATAN_SEPARATORS.split(str(raw))
    return [p.strip() for p in parts if p.strip()]


def _normalize_jabatan(raw: str, alias_map: dict[str, str]) -> tuple[list[str], list[str], list[str]]:
    """
    Returns:
        normalized  — list of canonical names
        unmapped    — list of tokens without a mapping
        tokens      — list of raw tokens after split
    """
    tokens = _split_jabatan(raw)
    normalized, unmapped = [], []
    seen = set()
    for tok in tokens:
        key = _normalize_col(tok)
        canonical = alias_map.get(key)
        if canonical:
            if canonical not in seen:
                normalized.append(canonical)
                seen.add(canonical)
        else:
            if tok and tok not in unmapped:
                unmapped.append(tok)
    return normalized, unmapped, tokens


# ═════════════════════════════════════════════════════════════════
# Step 1 — Validate
# ═════════════════════════════════════════════════════════════════

def run_validate(db: Session, analysis_id: int) -> dict:
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise ValueError("Analisis tidak ditemukan.")

    _upsert_step(db, analysis_id, PreprocessingStepEnum.validate, StepStatusEnum.running)

    try:
        df = _load_dataset(db, analysis)
        rows_in = len(df)

        # Map required columns (case-insensitive)
        col_map = {}
        missing = []
        for req in REQUIRED_COLUMNS:
            found = _find_col(df, req)
            if found:
                col_map[req] = found
            else:
                missing.append(req)

        # Per-column info
        col_info = []
        for col in df.columns:
            vals = df[col]
            null_count = int(vals.isna().sum()) + int((vals == "").sum()) + int((vals.astype(str).str.strip() == "nan").sum())
            # re-compute properly
            null_count = int(df[col].replace("", pd.NA).isna().sum())
            col_info.append({
                "column": col,
                "dtype": str(df[col].dtype),
                "non_null": int(df[col].replace("", pd.NA).notna().sum()),
                "null_count": null_count,
                "is_required": col in [col_map.get(r) for r in REQUIRED_COLUMNS],
                "status": "ok" if null_count == 0 else "has_nulls",
            })

        total_nulls = int(df.replace("", pd.NA).isna().sum().sum())
        is_valid = len(missing) == 0

        summary = {
            "is_valid": is_valid,
            "total_rows": rows_in,
            "total_cols": len(df.columns),
            "required_found": [col_map[r] for r in REQUIRED_COLUMNS if r in col_map],
            "required_missing": missing,
            "total_nulls": total_nulls,
            "col_info": col_info,
            "col_map": col_map,
            "columns": list(df.columns),
        }

        out_path = _step_path(analysis_id, "validate")
        df.to_csv(out_path, index=False)

        status = StepStatusEnum.completed if is_valid else StepStatusEnum.needs_review
        _upsert_step(
            db, analysis_id, PreprocessingStepEnum.validate, status,
            summary=summary, result_file=str(out_path), rows_in=rows_in, rows_out=rows_in,
        )

        # Update analysis status
        analysis.status = AnalysisStatusEnum.running if is_valid else AnalysisStatusEnum.failed
        analysis.started_at = analysis.started_at or datetime.now(timezone.utc)
        db.commit()

        return _safe_json(summary)

    except Exception as e:
        _upsert_step(db, analysis_id, PreprocessingStepEnum.validate,
                     StepStatusEnum.failed, error_msg=str(e))
        raise


# ═════════════════════════════════════════════════════════════════
# Step 2 — Clean
# ═════════════════════════════════════════════════════════════════

def run_clean(db: Session, analysis_id: int, confirm_empty_jabatan: bool = False) -> dict:
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise ValueError("Analisis tidak ditemukan.")

    # Validate must have run successfully
    val_step = db.query(AnalysisPreprocessingStep).filter_by(
        analysis_id=analysis_id, step=PreprocessingStepEnum.validate
    ).first()
    if not val_step or val_step.status not in (StepStatusEnum.completed, StepStatusEnum.needs_review):
        raise ValueError("Tahap Validasi belum selesai. Jalankan validasi terlebih dahulu.")

    _upsert_step(db, analysis_id, PreprocessingStepEnum.clean, StepStatusEnum.running)

    try:
        df = _load_dataset(db, analysis)
        rows_in = len(df)

        val_summary = json.loads(val_step.summary_json or "{}")
        col_map = val_summary.get("col_map", {})

        # --- normalize column names to standard ---
        rename = {}
        for std_name, found_name in col_map.items():
            if found_name != std_name:
                rename[found_name] = std_name
        if rename:
            df = df.rename(columns=rename)

        # Normalize whitespace in string columns
        for col in df.select_dtypes(include="object").columns:
            df[col] = df[col].astype(str).str.strip()
            df[col] = df[col].replace({"nan": "", "NaN": "", "None": ""})

        # --- exact duplicates ---
        dup_mask = df.duplicated(keep="first")
        n_exact_dup = int(dup_mask.sum())
        excluded_rows = []
        if n_exact_dup > 0:
            excluded_rows.extend(
                df[dup_mask].assign(_exclude_reason="Duplikat identik").to_dict(orient="records")
            )
        df = df[~dup_mask].copy()

        # --- validate Jumlah Jam Mengajar/Minggu ---
        def parse_jam(val):
            if val is None or val == "" or val == "nan":
                return None
            s = str(val).replace(",", ".").strip()
            try:
                v = float(s)
                return v
            except (ValueError, TypeError):
                return None

        if COL_JAM in df.columns:
            df["_jam_parsed"] = df[COL_JAM].apply(parse_jam)
            invalid_jam_mask = df["_jam_parsed"].isna() | (df["_jam_parsed"] < 0)
            n_invalid_jam = int(invalid_jam_mask.sum())
            excluded_rows.extend(
                df[invalid_jam_mask]
                    .drop(columns=["_jam_parsed"])
                    .assign(_exclude_reason="Jumlah Jam Mengajar tidak valid atau kosong")
                    .to_dict(orient="records")
            )
            df = df[~invalid_jam_mask].copy()
            # Update column with parsed float
            df[COL_JAM] = df["_jam_parsed"]
            df.drop(columns=["_jam_parsed"], inplace=True)
        else:
            n_invalid_jam = 0

        # --- missing Nama Guru / Sekolah ---
        needs_review_mask = pd.Series(False, index=df.index)
        if COL_NAMA in df.columns:
            needs_review_mask |= (df[COL_NAMA] == "") | df[COL_NAMA].isna()
        if COL_SEKOLAH in df.columns:
            needs_review_mask |= (df[COL_SEKOLAH] == "") | df[COL_SEKOLAH].isna()
        n_missing_identity = int(needs_review_mask.sum())

        # --- Jabatan Tambahan empty ---
        empty_jabatan_mask = pd.Series(False, index=df.index)
        if COL_JABATAN in df.columns:
            empty_jabatan_mask = (df[COL_JABATAN] == "") | df[COL_JABATAN].isna()
        n_empty_jabatan = int(empty_jabatan_mask.sum())

        # If admin confirmed, fill empty jabatan with placeholder
        if confirm_empty_jabatan and n_empty_jabatan > 0:
            df.loc[empty_jabatan_mask, COL_JABATAN] = "Tidak Ada Jabatan Tambahan"
            jabatan_confirmed = True
        else:
            jabatan_confirmed = False

        # --- potential duplicates (name + school same, row different) ---
        potential_dup_info = []
        if COL_NAMA in df.columns and COL_SEKOLAH in df.columns:
            dup_key_mask = df.duplicated(subset=[COL_NAMA, COL_SEKOLAH], keep=False)
            if dup_key_mask.any():
                pot_dup_counts = (
                    df[dup_key_mask]
                    .groupby([COL_NAMA, COL_SEKOLAH], dropna=False)
                    .size()
                    .reset_index(name="count")
                )
                for _, row in pot_dup_counts.iterrows():
                    potential_dup_info.append({
                        "nama": row[COL_NAMA],
                        "sekolah": row[COL_SEKOLAH],
                        "count": int(row["count"]),
                    })

        # --- save result ---
        out_path = _step_path(analysis_id, "clean")
        df.to_csv(out_path, index=False)

        # save excluded rows
        exc_path = _processed_dir(analysis_id) / "clean_excluded.json"
        with open(exc_path, "w") as f:
            json.dump([_safe_json(r) for r in excluded_rows], f, ensure_ascii=False, indent=2)

        needs_review = (n_empty_jabatan > 0 and not jabatan_confirmed) or n_missing_identity > 0

        summary = {
            "rows_in": rows_in,
            "rows_out": len(df),
            "n_exact_dup": n_exact_dup,
            "n_invalid_jam": n_invalid_jam,
            "n_missing_identity": n_missing_identity,
            "n_empty_jabatan": n_empty_jabatan,
            "jabatan_confirmed": jabatan_confirmed,
            "n_excluded": len(excluded_rows),
            "excluded_preview": [_safe_json(r) for r in excluded_rows[:50]],
            "potential_duplicates": potential_dup_info,
            "needs_review": needs_review,
            "excluded_file": str(exc_path),
        }

        status = StepStatusEnum.needs_review if needs_review else StepStatusEnum.completed
        _upsert_step(
            db, analysis_id, PreprocessingStepEnum.clean, status,
            summary=summary, result_file=str(out_path), rows_in=rows_in, rows_out=len(df),
        )
        # Invalidate downstream steps
        _invalidate_downstream(db, analysis_id, PreprocessingStepEnum.clean)

        return _safe_json(summary)

    except Exception as e:
        _upsert_step(db, analysis_id, PreprocessingStepEnum.clean,
                     StepStatusEnum.failed, error_msg=str(e))
        raise


# ═════════════════════════════════════════════════════════════════
# Step 3 — Normalize Jabatan
# ═════════════════════════════════════════════════════════════════

def run_normalize(db: Session, analysis_id: int) -> dict:
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise ValueError("Analisis tidak ditemukan.")

    clean_step = _require_prev_step(db, analysis_id, PreprocessingStepEnum.clean)
    _upsert_step(db, analysis_id, PreprocessingStepEnum.normalize, StepStatusEnum.running)

    try:
        df = pd.read_csv(clean_step.result_file)
        rows_in = len(df)

        alias_map = _build_alias_map(db)

        norm_rows = []
        all_unmapped = {}   # {token_lower: {"raw": token, "count": N, "examples": [...]}}

        for _, row in df.iterrows():
            raw_jabatan = str(row.get(COL_JABATAN, "") or "").strip()
            normalized, unmapped, tokens = _normalize_jabatan(raw_jabatan, alias_map)

            # Count unmapped
            for tok in unmapped:
                key = _normalize_col(tok)
                if key not in all_unmapped:
                    all_unmapped[key] = {"raw": tok, "count": 0, "examples": []}
                all_unmapped[key]["count"] += 1
                name = str(row.get(COL_NAMA, ""))
                if name and len(all_unmapped[key]["examples"]) < 5:
                    all_unmapped[key]["examples"].append(name)

            norm_rows.append({
                "jabatan_raw": raw_jabatan,
                "jabatan_tokens": " | ".join(tokens),
                "jabatan_normalized": " | ".join(normalized),
                "jabatan_unmapped": " | ".join(unmapped),
                "is_fully_mapped": len(unmapped) == 0 and len(tokens) > 0,
            })

        norm_df = pd.DataFrame(norm_rows)
        result_df = pd.concat([df.reset_index(drop=True), norm_df.reset_index(drop=True)], axis=1)

        out_path = _step_path(analysis_id, "normalize")
        result_df.to_csv(out_path, index=False)

        # unique jabatan stats
        all_raw_jabatan = []
        all_norm_jabatan = []
        for r in norm_rows:
            toks = [t.strip() for t in r["jabatan_tokens"].split("|") if t.strip()]
            norms = [n.strip() for n in r["jabatan_normalized"].split("|") if n.strip()]
            all_raw_jabatan.extend(toks)
            all_norm_jabatan.extend(norms)

        needs_review = len(all_unmapped) > 0

        summary = {
            "rows_in": rows_in,
            "rows_out": len(result_df),
            "unique_raw_jabatan": len(set(all_raw_jabatan)),
            "unique_norm_jabatan": len(set(all_norm_jabatan)),
            "n_fully_mapped": int(norm_df["is_fully_mapped"].sum()),
            "n_has_unmapped": int((~norm_df["is_fully_mapped"]).sum()),
            "unmapped_tokens": list(all_unmapped.values()),
            "needs_review": needs_review,
        }

        status = StepStatusEnum.needs_review if needs_review else StepStatusEnum.completed
        _upsert_step(
            db, analysis_id, PreprocessingStepEnum.normalize, status,
            summary=summary, result_file=str(out_path), rows_in=rows_in, rows_out=len(result_df),
        )
        _invalidate_downstream(db, analysis_id, PreprocessingStepEnum.normalize)
        return _safe_json(summary)

    except Exception as e:
        _upsert_step(db, analysis_id, PreprocessingStepEnum.normalize,
                     StepStatusEnum.failed, error_msg=str(e))
        raise


# ═════════════════════════════════════════════════════════════════
# Step 4 — Equivalence
# ═════════════════════════════════════════════════════════════════

def run_equivalence(db: Session, analysis_id: int) -> dict:
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise ValueError("Analisis tidak ditemukan.")

    norm_step = _require_prev_step(db, analysis_id, PreprocessingStepEnum.normalize)
    _upsert_step(db, analysis_id, PreprocessingStepEnum.equivalence, StepStatusEnum.running)

    try:
        df = pd.read_csv(norm_step.result_file)
        rows_in = len(df)

        # Snapshot active role references
        refs = db.query(RoleReference).filter(RoleReference.is_active == True).all()
        ref_map = {r.nama_jabatan.strip().lower(): r.jam_ekuivalen for r in refs}
        ref_snapshot = {r.nama_jabatan: r.jam_ekuivalen for r in refs}

        equiv_rows = []
        missing_refs = {}   # {jabatan: count}
        n_no_jabatan = 0
        n_one_jabatan = 0
        n_multi_jabatan = 0
        n_calculable = 0

        for _, row in df.iterrows():
            norm_str = str(row.get("jabatan_normalized", "") or "")
            norm_list = [n.strip() for n in norm_str.split("|") if n.strip()]

            details = []
            total = 0.0
            has_missing = False

            if not norm_list or norm_list == ["Tidak Ada Jabatan Tambahan"]:
                # No additional role
                n_no_jabatan += 1
                jam_ekuivalen = 0.0
                detail_str = "0 (tidak ada jabatan tambahan)"
            else:
                for jab in norm_list:
                    key = jab.strip().lower()
                    if key == "tidak ada jabatan tambahan":
                        details.append({"jabatan": jab, "jam": 0.0, "found": True})
                    elif key in ref_map:
                        jam = ref_map[key]
                        details.append({"jabatan": jab, "jam": jam, "found": True})
                        total += jam
                    else:
                        details.append({"jabatan": jab, "jam": None, "found": False})
                        has_missing = True
                        missing_refs[jab] = missing_refs.get(jab, 0) + 1

                jam_ekuivalen = total if not has_missing else None
                if len(norm_list) == 1:
                    n_one_jabatan += 1
                else:
                    n_multi_jabatan += 1
                if not has_missing:
                    n_calculable += 1

                jam_parts = []
                for d in details:
                    jam_parts.append(f"{d['jam'] if d['jam'] is not None else '?'}")
                detail_str = " + ".join(jam_parts) + f" = {jam_ekuivalen if jam_ekuivalen is not None else '?'}"

            equiv_rows.append({
                "jam_ekuivalen_detail": detail_str,
                "jam_ekuivalen_komponen": json.dumps([_safe_json(d) for d in details]),
                "Jam Ekuivalen Tugas Tambahan": jam_ekuivalen,
                "has_missing_ref": has_missing,
            })

        equiv_df = pd.DataFrame(equiv_rows)
        result_df = pd.concat([df.reset_index(drop=True), equiv_df.reset_index(drop=True)], axis=1)

        out_path = _step_path(analysis_id, "equivalence")
        result_df.to_csv(out_path, index=False)

        # save snapshot
        snap_path = _processed_dir(analysis_id) / "ref_snapshot.json"
        with open(snap_path, "w") as f:
            json.dump(ref_snapshot, f, ensure_ascii=False, indent=2)

        needs_review = len(missing_refs) > 0
        calculable_data = result_df[result_df["Jam Ekuivalen Tugas Tambahan"].notna()]
        jam_vals = calculable_data["Jam Ekuivalen Tugas Tambahan"].astype(float)

        summary = {
            "rows_in": rows_in,
            "rows_out": len(result_df),
            "n_calculable": n_calculable + n_no_jabatan,
            "n_no_jabatan": n_no_jabatan,
            "n_one_jabatan": n_one_jabatan,
            "n_multi_jabatan": n_multi_jabatan,
            "n_missing_refs": len(missing_refs),
            "missing_refs": [{"jabatan": k, "count": v} for k, v in missing_refs.items()],
            "ref_snapshot": ref_snapshot,
            "jam_min": float(jam_vals.min()) if len(jam_vals) > 0 else None,
            "jam_max": float(jam_vals.max()) if len(jam_vals) > 0 else None,
            "jam_mean": float(jam_vals.mean()) if len(jam_vals) > 0 else None,
            "needs_review": needs_review,
        }

        status = StepStatusEnum.needs_review if needs_review else StepStatusEnum.completed
        _upsert_step(
            db, analysis_id, PreprocessingStepEnum.equivalence, status,
            summary=summary, result_file=str(out_path), rows_in=rows_in, rows_out=len(result_df),
        )
        _invalidate_downstream(db, analysis_id, PreprocessingStepEnum.equivalence)
        return _safe_json(summary)

    except Exception as e:
        _upsert_step(db, analysis_id, PreprocessingStepEnum.equivalence,
                     StepStatusEnum.failed, error_msg=str(e))
        raise


# ═════════════════════════════════════════════════════════════════
# Step 5 — Outlier IQR
# ═════════════════════════════════════════════════════════════════

def run_outlier(db: Session, analysis_id: int) -> dict:
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise ValueError("Analisis tidak ditemukan.")

    equiv_step = _require_prev_step(db, analysis_id, PreprocessingStepEnum.equivalence)
    _upsert_step(db, analysis_id, PreprocessingStepEnum.outlier, StepStatusEnum.running)

    try:
        df = pd.read_csv(equiv_step.result_file)
        rows_in = len(df)

        # Only work on rows with valid jam values
        df[COL_JAM] = pd.to_numeric(df[COL_JAM], errors="coerce")
        df["Jam Ekuivalen Tugas Tambahan"] = pd.to_numeric(df["Jam Ekuivalen Tugas Tambahan"], errors="coerce")

        working = df.dropna(subset=[COL_JAM, "Jam Ekuivalen Tugas Tambahan"]).copy()

        def iqr_stats(series: pd.Series) -> dict:
            q1 = float(np.percentile(series, 25))
            median = float(np.percentile(series, 50))
            q3 = float(np.percentile(series, 75))
            iqr = q3 - q1
            lb = q1 - 1.5 * iqr
            ub = q3 + 1.5 * iqr
            outlier_mask = (series < lb) | (series > ub)
            return {
                "min": float(series.min()),
                "median": median,
                "max": float(series.max()),
                "q1": q1, "q3": q3, "iqr": iqr,
                "lower_bound": lb, "upper_bound": ub,
                "n_total": int(len(series)),
                "n_outlier": int(outlier_mask.sum()),
                "pct_outlier": round(100 * outlier_mask.sum() / max(len(series), 1), 2),
                "outlier_mask": outlier_mask,
            }

        jam_stats = iqr_stats(working[COL_JAM])
        ekuiv_stats = iqr_stats(working["Jam Ekuivalen Tugas Tambahan"])

        # Flag on full df
        df["is_outlier_jam"] = False
        df["is_outlier_ekuivalen"] = False
        df.loc[working.index, "is_outlier_jam"] = jam_stats.pop("outlier_mask")
        df.loc[working.index, "is_outlier_ekuivalen"] = ekuiv_stats.pop("outlier_mask")
        df["is_outlier"] = df["is_outlier_jam"] | df["is_outlier_ekuivalen"]

        out_path = _step_path(analysis_id, "outlier")
        df.to_csv(out_path, index=False)

        outlier_records = df[df["is_outlier"]][[
            COL_NAMA, COL_SEKOLAH, COL_JAM,
            "Jam Ekuivalen Tugas Tambahan", "is_outlier_jam", "is_outlier_ekuivalen"
        ]].to_dict(orient="records")

        summary = {
            "rows_in": rows_in,
            "rows_out": len(df),
            "jam_mengajar": jam_stats,
            "jam_ekuivalen": ekuiv_stats,
            "n_outlier_total": int(df["is_outlier"].sum()),
            "n_working_rows": len(working),
            "outlier_records": [_safe_json(r) for r in outlier_records],
        }

        _upsert_step(
            db, analysis_id, PreprocessingStepEnum.outlier, StepStatusEnum.completed,
            summary=summary, result_file=str(out_path), rows_in=rows_in, rows_out=len(df),
        )
        _invalidate_downstream(db, analysis_id, PreprocessingStepEnum.outlier)
        return _safe_json(summary)

    except Exception as e:
        _upsert_step(db, analysis_id, PreprocessingStepEnum.outlier,
                     StepStatusEnum.failed, error_msg=str(e))
        raise


# ═════════════════════════════════════════════════════════════════
# Step 6 — Square Root Transform
# ═════════════════════════════════════════════════════════════════

def run_transform(db: Session, analysis_id: int) -> dict:
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise ValueError("Analisis tidak ditemukan.")

    outlier_step = _require_prev_step(db, analysis_id, PreprocessingStepEnum.outlier)
    _upsert_step(db, analysis_id, PreprocessingStepEnum.transform, StepStatusEnum.running)

    try:
        df = pd.read_csv(outlier_step.result_file)
        rows_in = len(df)

        df[COL_JAM] = pd.to_numeric(df[COL_JAM], errors="coerce")
        df["Jam Ekuivalen Tugas Tambahan"] = pd.to_numeric(
            df["Jam Ekuivalen Tugas Tambahan"], errors="coerce"
        )

        working = df.dropna(subset=[COL_JAM, "Jam Ekuivalen Tugas Tambahan"]).copy()

        # Check for negative values
        neg_jam = working[working[COL_JAM] < 0]
        neg_ekuiv = working[working["Jam Ekuivalen Tugas Tambahan"] < 0]
        if len(neg_jam) > 0 or len(neg_ekuiv) > 0:
            raise ValueError(
                f"Ditemukan nilai negatif: {len(neg_jam)} pada Jam Mengajar, "
                f"{len(neg_ekuiv)} pada Jam Ekuivalen. Periksa tahap Pembersihan."
            )

        df["sqrt_jam_mengajar"] = np.nan
        df["sqrt_jam_ekuivalen"] = np.nan
        df.loc[working.index, "sqrt_jam_mengajar"] = np.sqrt(working[COL_JAM].astype(float))
        df.loc[working.index, "sqrt_jam_ekuivalen"] = np.sqrt(
            working["Jam Ekuivalen Tugas Tambahan"].astype(float)
        )

        out_path = _step_path(analysis_id, "transform")
        df.to_csv(out_path, index=False)

        def stats(series):
            s = series.dropna()
            return {
                "min": float(s.min()),
                "max": float(s.max()),
                "mean": float(s.mean()),
                "std": float(s.std()),
            }

        def make_hist(series, bins=10):
            s = series.dropna().astype(float)
            if len(s) == 0:
                return []
            if float(s.min()) == float(s.max()):
                return [{"bin": f"{s.min():.2f}", "count": int(len(s))}]
            counts, edges = np.histogram(s, bins=bins)
            return [
                {
                    "bin": f"{edges[i]:.1f}-{edges[i+1]:.1f}",
                    "count": int(counts[i]),
                }
                for i in range(len(counts))
            ]

        summary = {
            "rows_in": rows_in,
            "rows_out": len(df),
            "n_transformed": len(working),
            "jam_mengajar_before": stats(working[COL_JAM]),
            "jam_mengajar_after": stats(df["sqrt_jam_mengajar"]),
            "jam_ekuivalen_before": stats(working["Jam Ekuivalen Tugas Tambahan"]),
            "jam_ekuivalen_after": stats(df["sqrt_jam_ekuivalen"]),
            "histograms": {
                "jam_mengajar_before": make_hist(working[COL_JAM]),
                "jam_mengajar_after": make_hist(df["sqrt_jam_mengajar"]),
                "jam_ekuivalen_before": make_hist(working["Jam Ekuivalen Tugas Tambahan"]),
                "jam_ekuivalen_after": make_hist(df["sqrt_jam_ekuivalen"]),
            },
        }

        _upsert_step(
            db, analysis_id, PreprocessingStepEnum.transform, StepStatusEnum.completed,
            summary=summary, result_file=str(out_path), rows_in=rows_in, rows_out=len(df),
        )
        _invalidate_downstream(db, analysis_id, PreprocessingStepEnum.transform)
        return _safe_json(summary)

    except Exception as e:
        _upsert_step(db, analysis_id, PreprocessingStepEnum.transform,
                     StepStatusEnum.failed, error_msg=str(e))
        raise


# ═════════════════════════════════════════════════════════════════
# Step 7 — Z-Score Standardize
# ═════════════════════════════════════════════════════════════════

def run_standardize(db: Session, analysis_id: int) -> dict:
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise ValueError("Analisis tidak ditemukan.")

    transform_step = _require_prev_step(db, analysis_id, PreprocessingStepEnum.transform)
    _upsert_step(db, analysis_id, PreprocessingStepEnum.standardize, StepStatusEnum.running)

    try:
        df = pd.read_csv(transform_step.result_file)
        rows_in = len(df)

        working_mask = df["sqrt_jam_mengajar"].notna() & df["sqrt_jam_ekuivalen"].notna()
        working = df[working_mask].copy()

        X = working[["sqrt_jam_mengajar", "sqrt_jam_ekuivalen"]].astype(float).values
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        df["z_jam_mengajar"] = np.nan
        df["z_jam_ekuivalen"] = np.nan
        df.loc[working.index, "z_jam_mengajar"] = X_scaled[:, 0]
        df.loc[working.index, "z_jam_ekuivalen"] = X_scaled[:, 1]

        out_path = _step_path(analysis_id, "standardize")
        df.to_csv(out_path, index=False)

        # Final dataset — only fully preprocessed rows
        final_df = df[df["z_jam_mengajar"].notna() & df["z_jam_ekuivalen"].notna()].copy()
        final_path = _processed_dir(analysis_id) / "final.csv"
        final_df.to_csv(final_path, index=False)

        # Save scaler params
        scaler_params = {
            "mean_sqrt_jam_mengajar": float(scaler.mean_[0]),
            "mean_sqrt_jam_ekuivalen": float(scaler.mean_[1]),
            "std_sqrt_jam_mengajar": float(scaler.scale_[0]),
            "std_sqrt_jam_ekuivalen": float(scaler.scale_[1]),
        }
        scaler_path = _processed_dir(analysis_id) / "scaler_params.json"
        with open(scaler_path, "w") as f:
            json.dump(scaler_params, f)

        def stats_pair(before_series, after_series):
            b = before_series.dropna()
            a = after_series.dropna()
            return {
                "before_mean": float(b.mean()),
                "before_std": float(b.std()),
                "after_mean": float(a.mean()),
                "after_std": float(a.std()),
            }

        summary = {
            "rows_in": rows_in,
            "rows_out": len(final_df),
            "n_standardized": len(working),
            "scaler_params": scaler_params,
            "jam_mengajar": stats_pair(df["sqrt_jam_mengajar"], df["z_jam_mengajar"]),
            "jam_ekuivalen": stats_pair(df["sqrt_jam_ekuivalen"], df["z_jam_ekuivalen"]),
        }

        # Update analysis with completion
        analysis.status = AnalysisStatusEnum.completed
        analysis.completed_at = datetime.now(timezone.utc)
        db.commit()

        _upsert_step(
            db, analysis_id, PreprocessingStepEnum.standardize, StepStatusEnum.completed,
            summary=summary, result_file=str(out_path), rows_in=rows_in, rows_out=len(final_df),
        )
        return _safe_json(summary)

    except Exception as e:
        _upsert_step(db, analysis_id, PreprocessingStepEnum.standardize,
                     StepStatusEnum.failed, error_msg=str(e))
        raise


# ═════════════════════════════════════════════════════════════════
# Final Data & Export
# ═════════════════════════════════════════════════════════════════

def get_final_data(db: Session, analysis_id: int) -> dict:
    std_step = db.query(AnalysisPreprocessingStep).filter_by(
        analysis_id=analysis_id, step=PreprocessingStepEnum.standardize
    ).first()
    if not std_step or std_step.status != StepStatusEnum.completed:
        raise ValueError("Standardisasi belum selesai.")

    final_path = _processed_dir(analysis_id) / "final.csv"
    if not final_path.exists():
        raise FileNotFoundError("File final tidak ditemukan.")

    df = pd.read_csv(final_path)
    # Replace NaN with None for JSON
    json_str = df.to_json(orient="records", date_format="iso", force_ascii=False)
    rows = json.loads(json_str)
    columns = list(df.columns)

    outlier_step = db.query(AnalysisPreprocessingStep).filter_by(
        analysis_id=analysis_id, step=PreprocessingStepEnum.outlier
    ).first()
    outlier_summary = json.loads(outlier_step.summary_json or "{}") if outlier_step else {}
    std_summary = json.loads(std_step.summary_json or "{}")
    clean_step = db.query(AnalysisPreprocessingStep).filter_by(
        analysis_id=analysis_id, step=PreprocessingStepEnum.clean
    ).first()
    clean_summary = json.loads(clean_step.summary_json or "{}") if clean_step else {}

    # Scatter data for viz
    scatter = df[["z_jam_mengajar", "z_jam_ekuivalen"]].dropna().to_dict(orient="records")

    return {
        "rows": rows,
        "columns": columns,
        "row_count": len(df),
        "scatter_data": [_safe_json(r) for r in scatter],
        "summary": {
            "rows_initial": clean_summary.get("rows_in", 0),
            "rows_after_clean": clean_summary.get("rows_out", 0),
            "rows_final": len(df),
            "rows_excluded": clean_summary.get("n_excluded", 0),
            "n_outlier_flagged": outlier_summary.get("n_outlier_total", 0),
            "n_clustering_vars": 2,
            "status": "completed",
        },
    }


def build_export_excel(db: Session, analysis_id: int) -> bytes:
    """Build a multi-sheet Excel workbook with all preprocessing stages. Returns bytes."""
    proc_dir = _processed_dir(analysis_id)

    step_files = {
        "Data_Bersih": "clean.csv",
        "Normalisasi_Jabatan": "normalize.csv",
        "Ekuivalensi": "equivalence.csv",
        "Identifikasi_Outlier": "outlier.csv",
        "Transformasi_Sqrt": "transform.csv",
        "ZScore_Final": "standardize.csv",
    }

    from io import BytesIO
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for sheet_name, fname in step_files.items():
            fpath = proc_dir / fname
            if fpath.exists():
                df = pd.read_csv(fpath)
                df.to_excel(writer, sheet_name=sheet_name, index=False)

        # Audit sheet
        steps = db.query(AnalysisPreprocessingStep).filter_by(analysis_id=analysis_id).all()
        audit_rows = []
        for s in steps:
            summary = json.loads(s.summary_json or "{}")
            audit_rows.append({
                "Tahap": s.step.value,
                "Status": s.status.value,
                "Baris Masuk": s.rows_in,
                "Baris Keluar": s.rows_out,
                "Mulai": s.started_at.isoformat() if s.started_at else "",
                "Selesai": s.completed_at.isoformat() if s.completed_at else "",
                "Keterangan": s.error_message or "",
            })
        if audit_rows:
            pd.DataFrame(audit_rows).to_excel(writer, sheet_name="Audit_Preprocessing", index=False)

    return buf.getvalue()


# ─────────────────────── Utility ──────────────────────────────────

def _require_prev_step(
    db: Session,
    analysis_id: int,
    step: PreprocessingStepEnum,
) -> AnalysisPreprocessingStep:
    rec = db.query(AnalysisPreprocessingStep).filter_by(
        analysis_id=analysis_id, step=step
    ).first()
    if not rec or rec.status not in (StepStatusEnum.completed, StepStatusEnum.needs_review):
        raise ValueError(
            f"Tahap '{step.value}' belum selesai. Jalankan tahap sebelumnya terlebih dahulu."
        )
    if not rec.result_file or not Path(rec.result_file).exists():
        raise FileNotFoundError(
            f"File hasil tahap '{step.value}' tidak ditemukan. Jalankan ulang tahap tersebut."
        )
    return rec


STEP_ORDER = [
    PreprocessingStepEnum.validate,
    PreprocessingStepEnum.clean,
    PreprocessingStepEnum.normalize,
    PreprocessingStepEnum.equivalence,
    PreprocessingStepEnum.outlier,
    PreprocessingStepEnum.transform,
    PreprocessingStepEnum.standardize,
]


def _invalidate_downstream(
    db: Session,
    analysis_id: int,
    after_step: PreprocessingStepEnum,
) -> None:
    """Mark all steps after `after_step` as pending (invalidated)."""
    idx = STEP_ORDER.index(after_step)
    downstream = STEP_ORDER[idx + 1:]
    for step in downstream:
        rec = db.query(AnalysisPreprocessingStep).filter_by(
            analysis_id=analysis_id, step=step
        ).first()
        if rec and rec.status in (StepStatusEnum.completed, StepStatusEnum.needs_review):
            rec.status = StepStatusEnum.pending
            rec.summary_json = None
            rec.result_file = None
    db.commit()


# ═════════════════════════════════════════════════════════════════
# Step Preview
# ═════════════════════════════════════════════════════════════════

def get_step_preview(db: Session, analysis_id: int, step: str, limit: int = 200) -> dict:
    """Return first `limit` rows of a step's CSV for preview."""
    step_rec = db.query(AnalysisPreprocessingStep).filter_by(
        analysis_id=analysis_id, step=step
    ).first()
    if not step_rec or not step_rec.result_file:
        raise ValueError(f"Step '{step}' belum memiliki hasil. Jalankan langkah tersebut terlebih dahulu.")

    path = Path(step_rec.result_file)
    if not path.exists():
        raise FileNotFoundError(f"File hasil step '{step}' tidak ditemukan.")

    df_full = pd.read_csv(path)
    total_rows = len(df_full)
    df = df_full.head(limit)
    json_str = df.to_json(orient="records", date_format="iso", force_ascii=False)
    rows = json.loads(json_str)

    return {
        "rows": [_safe_json(r) for r in rows],
        "columns": list(df.columns),
        "total_rows": total_rows,
        "step": step,
    }
