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
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.services.equivalence_calculator import (
    EQUIVALENCE_FORMULA_TEXT,
    EQUIVALENCE_FORMULA_VERSION,
    ROLE_CATEGORIES,
    calculate_total_equivalence,
)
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

# Default normalization map — seed data for first run (Guru Wali & Wali Kelas kept strictly separate)
DEFAULT_ALIAS_MAP: dict[str, str] = {
    "walas":                                      "Wali Kelas",
    "wali kelas":                                 "Wali Kelas",
    "walikelas":                                  "Wali Kelas",
    "wk":                                         "Wali Kelas",
    "guru wali":                                  "Guru Wali",
    "gr.wali":                                    "Guru Wali",
    "gr. wali":                                   "Guru Wali",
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
    "ketua program keahlian":                     "Ketua Program Keahlian",
    "ketua kompetensi keahlian":                  "Ketua Program Keahlian",
    "kaprog":                                     "Ketua Program Keahlian",
    "kaprodi":                                    "Ketua Program Keahlian",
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
    "kepala bengkel":                             "Kepala Bengkel",
    "ka. bengkel":                                "Kepala Bengkel",
    "kabeng":                                     "Kepala Bengkel",
    "kepala unit produksi":                       "Kepala Unit Produksi/Teaching Factory",
    "kepala teaching factory":                    "Kepala Unit Produksi/Teaching Factory",
    "kepala tefa":                                "Kepala Unit Produksi/Teaching Factory",
    "kepala unit produksi/teaching factory":      "Kepala Unit Produksi/Teaching Factory",
    "kepala perpustakaan":                        "Kepala Perpustakaan",
    "guru pembimbing khusus":                     "Guru Pembimbing Khusus",
    "gpk":                                        "Guru Pembimbing Khusus",
    "kepala tata usaha":                          "Kepala Tata Usaha",
    "bendahara":                                  "Bendahara",
    "operator sekolah":                           "Operator Sekolah",
    "tidak ada":                                  "Tidak Ada Jabatan Tambahan",
    "tidak ada jabatan":                          "Tidak Ada Jabatan Tambahan",
    "tidak ada jabatan tambahan":                 "Tidak Ada Jabatan Tambahan",
    "0":                                          "Tidak Ada Jabatan Tambahan",
    "-":                                          "Tidak Ada Jabatan Tambahan",
    "":                                           "Tidak Ada Jabatan Tambahan",
}

JABATAN_SEPARATORS = re.compile(r"[+,;/\n]|\bdan\b", re.IGNORECASE)
JAM_UNIT_PATTERN = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*jam\.?(?=\s|$|[,;/+)])", re.IGNORECASE)


def _strip_jam_unit(val: str) -> tuple[str, bool]:
    """Remove trailing 'jam' unit from numeric-jam strings like '24 jam' -> '24'."""
    cleaned, count = JAM_UNIT_PATTERN.subn(r"\1", val)
    return cleaned.strip(), count > 0


_NO_ROLE_KEYS = {
    "", "-", "--", "—",
    "tidak ada", "tidak ada jabatan", "tidak ada jabatan tambahan",
}


def _merge_jabatan_values(values: list[str]) -> str:
    """Combine multiple Jabatan Tambahan strings, splitting tokens and deduplicating case-insensitively."""
    real_roles: list[str] = []
    seen_lower: set[str] = set()
    placeholders: list[str] = []

    for raw in values:
        s = "" if raw is None else str(raw).strip()
        if not s or s.lower() == "nan":
            continue
        for tok in _split_jabatan(s):
            clean_tok = re.sub(r"\s+", " ", tok.strip())
            key = clean_tok.lower()
            if key in _NO_ROLE_KEYS:
                if clean_tok not in placeholders:
                    placeholders.append(clean_tok)
            elif key not in seen_lower:
                seen_lower.add(key)
                real_roles.append(clean_tok)

    if real_roles:
        return " + ".join(real_roles)
    if placeholders:
        return placeholders[0]
    return ""


def _merge_duplicate_nama_sekolah(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict], int]:
    """
    Merge rows sharing the same (Nama Guru SMA, Nama Sekolah SMA) case-insensitively:
      - Keep highest Jumlah Jam Mengajar/Minggu
      - Merge and deduplicate Jabatan Tambahan tokens
    Rows with empty Nama or Sekolah are left separate for missing-identity review.
    """
    if COL_NAMA not in df.columns or COL_SEKOLAH not in df.columns or df.empty:
        return df, [], 0

    def _norm_key(v: Any) -> str:
        s = "" if v is None else str(v)
        if s.lower() == "nan":
            return ""
        return re.sub(r"\s+", " ", s.strip()).lower()

    groups: dict[tuple[str, str], list[dict]] = {}
    order: list[tuple[str, str] | tuple[str, int]] = []
    unkeyed: dict[int, dict] = {}

    for idx, row in df.iterrows():
        rec = row.to_dict()
        nk = _norm_key(rec.get(COL_NAMA))
        sk = _norm_key(rec.get(COL_SEKOLAH))
        if not nk or not sk:
            marker = ("__unkeyed__", int(len(order)))
            unkeyed[marker[1]] = rec
            order.append(marker)
        else:
            key = (nk, sk)
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append(rec)

    out_rows: list[dict] = []
    merged_info: list[dict] = []
    n_removed = 0

    for item in order:
        if item[0] == "__unkeyed__":
            out_rows.append(unkeyed[item[1]])
            continue

        recs = groups[item]
        if len(recs) == 1:
            out_rows.append(recs[0])
            continue

        # Pick row with highest Jumlah Jam Mengajar/Minggu as base
        best_rec = recs[0]
        if COL_JAM in df.columns:
            best_jam = -1.0
            for r in recs:
                try:
                    jval = float(r.get(COL_JAM))
                except (TypeError, ValueError):
                    jval = -1.0
                if jval > best_jam:
                    best_jam = jval
                    best_rec = r

        merged = dict(best_rec)
        if COL_JABATAN in df.columns:
            merged[COL_JABATAN] = _merge_jabatan_values([r.get(COL_JABATAN, "") for r in recs])

        out_rows.append(merged)
        n_removed += len(recs) - 1
        merged_info.append({
            "nama": merged.get(COL_NAMA),
            "sekolah": merged.get(COL_SEKOLAH),
            "count": len(recs),
            "jam_mengajar": _safe_json(merged.get(COL_JAM)),
            "jabatan_gabungan": merged.get(COL_JABATAN, ""),
        })

    merged_df = pd.DataFrame(out_rows, columns=df.columns)
    return merged_df, merged_info, n_removed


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


def _find_ket_pensiun_col(df: pd.DataFrame) -> Optional[str]:
    """Locate 'Ket : Pensiun/Mutasi/MD' column regardless of spacing or casing."""
    for c in df.columns:
        compact = re.sub(r"\s+", "", str(c)).lower()
        if compact == "ket:pensiun/mutasi/md" or "pensiun/mutasi/md" in compact:
            return c
    return None


def _norm_space(val: Any) -> str:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return ""
    s = unicodedata.normalize("NFKC", str(val)).casefold()
    return re.sub(r"\s+", " ", s).strip()


def _norm_compact(val: Any) -> str:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return ""
    s = unicodedata.normalize("NFKC", str(val)).casefold()
    return re.sub(r"[\s.\-]+", "", s).strip()


# ── Cell 6 reference: Role prefix & splitting patterns ───────────────────────

_PLACEHOLDER_ROLES = {
    "-", "–", "—", "―",
    "tidak ada", "tidak ada jabatan", "tidak ada jabatan tambahan",
    "nihil", "none", "nan", "0", "",
}

_POLA_AWAL_JABATAN = re.compile(
    r"^(?:"
    r"wakasis\b|wakakur\b|wakasek\b|wakepsek\b|waka\b|wakil\b|"
    r"wali\b|walas\b|walikelas\b|wals\b|guru\b|gr\.?\s*(?:wali|piket)\b|gpk\b|"
    r"kepsek\b|kepala\b|kalab\b|kapus\b|kabeng\b|kaprog\b|kaprodi\b|ketua\b|"
    r"ka\.?\s*(?:lab|labor|pustaka|perpus|bengkel)\b|"
    r"kep\.?\s*(?:lab|labor|pustaka|perpus|bengkel)\b|"
    r"pembina\b|pemb\.?\b|pem\b|koordinator\b|koord\.?\b|koor\.?\b|koo\.?\b|"
    r"angg(?:ota)?\.?\s*tppk\b|tim\s+(?:tppk|kkg|mgmp)\b|tppk\b|piket\b|pengurus\b|tutor\b|"
    r"instruktur\b|bendahara\b|mgmp\b|kkg\b|mpk\b|bkk\b|lsp[\s\-]*p1\b|"
    r"ekskul\b|ekstra\b|ekstrakurikuler\b|ekstrakulikuler\b|"
    r"eksul\b|eskul\b|p5\b|pbp\b|"
    r"tahfizh\b|tahfidz\b|passusbra\b|paskibra\b|pramuka\b|korsik\b|pmr\b|uks\b"
    r")",
    flags=re.IGNORECASE,
)

_AWAL_LOOKAHEAD = (
    r"(?:wakasis|wakakur|wakasek|wakepsek|waka\b|wakil\b|"
    r"wali\b|walas\b|walikelas\b|wals\b|guru\b|gr\.?\s*(?:wali|piket)\b|gpk\b|"
    r"kepsek\b|kepala\b|kalab\b|kapus\b|kabeng\b|kaprog\b|kaprodi\b|ketua\b|"
    r"pembina\b|pemb\.?(?=\s|[A-Za-z])|pem\b|"
    r"koordinator\b|koord\.?(?=\s|[A-Za-z])|koor\.?(?=\s|[A-Za-z])|koo\.?(?=\s|[A-Za-z])|"
    r"anggota\s+tppk\b|tim\s+(?:tppk|kkg|mgmp)\b|tppk\b|piket\b|pengurus\b|tutor\b|"
    r"instruktur\b|bendahara\b|mgmp\b|kkg\b|mpk\b|bkk\b|lsp[\s\-]*p1\b|"
    r"ekskul\b|ekstra\b|ekstrakurikuler\b|p5\b|pbp\b|"
    r"tahfizh\b|tahfidz\b|passusbra\b|paskibra\b|pramuka\b|korsik\b|pmr\b|uks\b)"
)

_REGEX_ROLE_CANDIDATES: list[tuple[str, list[str]]] = [
    ("WAKA", ["Wakil Kepala Satuan Pendidikan", "Wakil Kepala Sekolah", "Waka Kurikulum", "Waka Kesiswaan", "Waka Sarpras", "Waka Humas", "Wakil Kurikulum", "Wakil Kesiswaan", "Wakil Humas", "Wakil Sarpras"]),
    ("KAPROG", ["Ketua Program Keahlian", "Ketua Kompetensi Keahlian", "Kaprodi"]),
    ("KALAB", ["Kepala Laboratorium", "Kepala Labor", "Kepala Lab", "Ka. Labor", "Kalab"]),
    ("KAPUS", ["Kepala Perpustakaan", "Kepala Pustaka", "Ka. Perpustakaan", "Ka. Pustaka", "Kapus"]),
    ("KABENG", ["Kepala Bengkel", "Ka. Bengkel", "Kabeng"]),
    ("TEFA", ["Kepala Unit Produksi/Teaching Factory", "Kepala Unit Produksi", "Kepala Teaching Factory", "Kepala TEFA"]),
    ("GPK", ["Guru Pembimbing Khusus", "GPK"]),
    ("GURU_WALI", ["Guru Wali", "Guru wali", "Gr.Wali"]),
    ("WALAS", ["Wali Kelas", "Walikelas", "Walas"]),
    ("P5", ["Koordinator Pembelajaran Berbasis Projek", "Koordinator Projek", "Koord Projek", "Koordinator P5", "Koor. PBP", "Koor Kokurikuler"]),
    ("PKG", ["Koordinator Pengelolaan Kinerja Guru", "Koordinator PKG", "Koord PKG", "Koor Peng. Kinerja Guru"]),
    ("PKB", ["Koordinator Pengembangan Kompetensi", "Koord Pengembangan Kompetensi", "Koord. PKB"]),
    ("INKLUSI", ["Koordinator Pembelajaran Pendidikan Inklusi", "Koor Pem Pend Inklusi"]),
    ("KOOR_TPPK", ["Koordinator TPPK", "Koor TPPK", "Koor. TPPK"]),
    ("TPPK", ["Anggota TPPK", "anggota TPPK", "angg. TPPK", "Tim TPPK", "TPPK"]),
    ("PIKET", ["Guru Piket", "Gr.Piket", "Piket", "Piket PBM"]),
    ("OSIS", ["Pembina Organisasi Siswa Intra Sekolah (OSIS)", "Pembina OSIS", "Pemb. OSIS", "Pemb osis", "Pem OSIS"]),
    ("MPK", ["Pembina Organisasi Siswa (MPK)", "MPK"]),
    ("KOOR_MGMP", ["Koordinator KKG/MGMP", "Koor KKG", "Koor.MGMP"]),
    ("MGMP", ["Peserta Program Pengembangan Kompetensi Terstruktur (KKG/MGMP)", "MGMP", "Tim KKG"]),
    ("BOS", ["Bendahara BOS / Pengelola Administrasi Keuangan Dana BOS", "Bendahara BOS"]),
    ("INSTRUKTUR", ["Instruktur/Narasumber/Fasilitator Program Pengembangan Kompetensi Nasional", "Instruktur"]),
    ("EKSKUL", ["Pembina Ekstrakurikuler", "Pembina Ekskul", "Pemb Ekskul", "Ekskul"]),
]


def _resolve_ref_target(
    candidates: list[str],
    exact_ref: dict[str, str],
    compact_ref: dict[str, str],
) -> Optional[str]:
    """Return the user's uploaded RoleReference name matching a category, or None if absent."""
    for cand in candidates:
        ek = _norm_space(cand)
        if ek in exact_ref:
            return exact_ref[ek]
        ck = _norm_compact(cand)
        if ck in compact_ref:
            return compact_ref[ck]
    return None


def _build_lookup_maps(
    db: Session,
) -> tuple[
    dict[str, str],
    dict[str, str],
    dict[str, str],
    dict[str, str],
    dict[str, str],
    dict[str, str],
    list[str],
]:
    """
    Build lookup maps for Step 3 normalization while strictly adhering to
    role names uploaded by the user in RoleReference / RoleAlias.

    Returns:
        ref_map      — exact RoleReference lowercase key -> RoleReference.nama_jabatan (raw)
        compact_ref  — compact (dot/space/hyphen-stripped) key -> RoleReference.nama_jabatan (raw)
        alias_map    — RoleAlias + DEFAULT_ALIAS_MAP (filtered by active refs) key -> target raw name
        compact_alias— compact RoleAlias key -> target raw name
        category_map — regex category key (WAKA, KALAB, ...) -> matching RoleReference.nama_jabatan
        posisi_map   — norm_space(RoleReference.nama_jabatan) -> normalized display name (posisi_detail)
        known_phrases— RoleReference.nama_jabatan containing ',' or '/', sorted longest first
    """
    refs = db.query(RoleReference).filter(RoleReference.is_active == True).all()
    ref_map: dict[str, str] = {}
    compact_ref: dict[str, str] = {}
    posisi_map: dict[str, str] = {}
    known_phrases: list[str] = []
    for r in refs:
        ek = _norm_space(r.nama_jabatan)
        ck = _norm_compact(r.nama_jabatan)
        if ek:
            ref_map[ek] = r.nama_jabatan
            pos = str(r.posisi_detail or "").strip()
            posisi_map[ek] = pos if pos and pos.lower() != "gpk_verified" else r.nama_jabatan
        if ck:
            compact_ref[ck] = r.nama_jabatan
        if "," in r.nama_jabatan or "/" in r.nama_jabatan:
            known_phrases.append(r.nama_jabatan)

    known_phrases.sort(key=len, reverse=True)

    alias_map: dict[str, str] = {}
    compact_alias: dict[str, str] = {}

    extra_defaults = {
        **DEFAULT_ALIAS_MAP,
        "tim kkg/mgmp": "Tim KKG",
        "pemb,pramuka": "Pembina Pramuka",
        "pemb, pramuka": "Pembina Pramuka",
        "pemb,ekskul pmr": "Pemb. Ekskul PMR",
        "pemb, ekskul pmr": "Pemb. Ekskul PMR",
        "wakil sarana/prasarana": "Prasarana" if "prasarana" in ref_map else "Wakil Sarana Prasarana",
    }

    for k, default_canon in extra_defaults.items():
        nk = _norm_space(k)
        if default_canon == "Tidak Ada Jabatan Tambahan":
            alias_map[nk] = default_canon
        elif not ref_map:
            alias_map[nk] = default_canon
        else:
            dc_space = _norm_space(default_canon)
            dc_compact = _norm_compact(default_canon)
            if dc_space in ref_map:
                alias_map[nk] = ref_map[dc_space]
            elif dc_compact in compact_ref:
                alias_map[nk] = compact_ref[dc_compact]

    aliases = db.query(RoleAlias).filter(RoleAlias.is_active == True).all()
    for a in aliases:
        ak = _norm_space(a.alias)
        ck = _norm_compact(a.alias)
        if ak:
            alias_map[ak] = a.canonical
        if ck:
            compact_alias[ck] = a.canonical

    category_map: dict[str, str] = {}
    for cat_key, candidates in _REGEX_ROLE_CANDIDATES:
        target = _resolve_ref_target(candidates, ref_map, compact_ref)
        if target:
            category_map[cat_key] = target

    return ref_map, compact_ref, alias_map, compact_alias, category_map, posisi_map, known_phrases


def _build_alias_map(db: Session) -> dict[str, str]:
    ref_map, _, alias_map, _, _, _, _ = _build_lookup_maps(db)
    merged = dict(alias_map)
    merged.update(ref_map)
    return merged


def _classify_by_regex(teks_asli: str) -> Optional[str]:
    """
    Classify a single role token using Cell 6 abbreviation expansion & regex hierarchy.
    Returns regex category key (e.g. 'WAKA', 'WALAS', 'EKSKUL') or None if unmapped.
    """
    teks = unicodedata.normalize("NFKC", str(teks_asli)).casefold()
    teks = re.sub(r"\s+", " ", teks).strip()
    if not teks:
        return None

    # B. Expand common abbreviations safely (require '.' or word boundary + whitespace)
    teks = re.sub(r"\bgr(?:\.\s*|\b\s+)", "guru ", teks)
    teks = re.sub(r"\b(?:koord|koor|koo|kkord)(?:\.\s*|\b\s+)", "koordinator ", teks)
    teks = re.sub(r"\bpemb(?:\.\s*|\b\s+)", "pembina ", teks)
    teks = re.sub(r"\s+", " ", teks).strip()

    # C. Kepala sekolah is NOT mapped to Wakil Kepala Sekolah (must be explicit ref/alias or reviewed)
    if re.search(r"\bkepsek\b|\bkepala sekolah\b", teks) and "wakil" not in teks:
        return None

    # D. Wakil Kepala Sekolah
    if (
        re.search(r"\b(?:wakasis|wakakur|wakasek|waka|wakahumas|wakepsek|wasarpras)\b", teks)
        or "wakil kepala" in teks
        or "wakil kepsek" in teks
        or re.search(
            r"\bwakil\s+(?:(?:bid\.?|bidang)\s+)?(?:kesiswaan|kurikulum|sarpras|sapras|sarana|prasarana|humas)\b",
            teks,
        )
    ):
        return "WAKA"

    # E. Kepala Laboratorium
    if (
        re.search(r"\bkalab\b", teks)
        or re.search(r"\b(?:ka|kep|kepala)\.?\s*(?:lab|labor|laboratorium)\b", teks)
        or "kepala laboratorium" in teks
    ):
        return "KALAB"

    # F. Kepala Perpustakaan
    if (
        re.search(r"\bkapus\b", teks)
        or re.search(r"\b(?:ka|kep|kepala)\.?\s*(?:pustaka|perpus|perpustakaan)\b", teks)
        or "kepala perpustakaan" in teks
    ):
        return "KAPUS"

    # F2. Ketua Program Keahlian
    if (
        "ketua program keahlian" in teks
        or "ketua kompetensi keahlian" in teks
        or re.search(r"\bkaprog\b|\bkaprodi\b", teks)
    ):
        return "KAPROG"

    # F3. Kepala Bengkel
    if re.search(r"\bkabeng\b", teks) or re.search(r"\b(?:ka|kep|kepala)\.?\s*bengkel\b", teks):
        return "KABENG"

    # F4. Kepala Unit Produksi / Teaching Factory
    if (
        "unit produksi" in teks
        or "teaching factory" in teks
        or re.search(r"\btefa\b", teks)
    ) and ("kepala" in teks or "tefa" in teks):
        return "TEFA"

    # F5. Guru Pembimbing Khusus (GPK)
    if (
        "guru pembimbing khusus" in teks
        or re.search(r"\bgpk\b", teks)
        or (re.search(r"\bpembimbing\s+khusus\b", teks) and "inklusi" not in teks)
    ):
        return "GPK"

    # G. Guru Wali checked BEFORE Wali Kelas
    if re.search(r"\bguru\s+wali\b", teks):
        return "GURU_WALI"

    # H. Wali Kelas
    if re.search(r"\bwali\s+kelas\b", teks) or re.search(r"\bwalas\b|\bwalikelas\b|\bwals\b", teks):
        return "WALAS"

    # I. Koordinator Projek / P5 / PBP / Kokurikuler
    if (
        re.search(r"\b(?:p5|pbp)\b", teks)
        or ("koordinator" in teks and re.search(r"\b(?:projek|proyek|kokurikuler)\b", teks))
        or re.search(r"\b(?:koordinator|koord)\s+(?:pembelajaran\s+berbasis\s+)?projek\b", teks)
    ):
        return "P5"

    # J. Koordinator PKG
    if "pengelolaan kinerja guru" in teks or re.search(r"\bkoordinator\s+pkg\b|\bpkg\b", teks):
        return "PKG"

    # K. Koordinator PKB / Pengembangan Kompetensi
    if "pengembangan kompetensi" in teks or re.search(r"\bpkb\b", teks):
        return "PKB"

    # L. Koordinator TPPK
    if "tppk" in teks and "koordinator" in teks:
        return "KOOR_TPPK"

    # M. Anggota TPPK
    if re.search(r"\btppk\b", teks):
        return "TPPK"

    # N. Guru Piket
    if "piket" in teks:
        return "PIKET"

    # O. Pembina OSIS / MPK
    if re.search(r"\b(?:osis|mpk)\b", teks) and re.search(r"\b(?:pembina|pem)\b", teks):
        return "OSIS" if "osis" in teks else "MPK"

    # P. KKG / MGMP
    if re.search(r"\b(?:kkg|mgmp)\b", teks):
        return "KOOR_MGMP" if "koordinator" in teks else "MGMP"

    # Q. Bendahara BOS
    if "bendahara" in teks and "bos" in teks:
        return "BOS"

    # R. Instruktur
    if "instruktur" in teks:
        return "INSTRUKTUR"

    # S. Ekstrakurikuler
    if re.search(
        r"\b(?:pembina|ekskul|ekstra|ekstrakurikuler|ekstrakulikuler|"
        r"eskul|eksul|ekskula|pramuka|pmr|uks|korsik|passusbra)\b",
        teks,
        flags=re.IGNORECASE,
    ):
        return "EKSKUL"

    return None


def _prefiks_ekstrakurikuler(teks: str) -> str:
    s = str(teks).strip()
    patterns = [
        (r"^(?:pembina|pemb\.?)\s+(?:eks?kul|ekstra|ekstrakurikuler|ekstrakulikuler|eskul|eksul|ekskula)\b", "Pembina Ekskul"),
        (r"^(?:koordinator|koord\.?|koor\.?|koo\.?)\s+(?:eks?tra|ekskul|eksta|ektra)\b", "Koord Ekstra"),
        (r"^(?:pembina|pemb\.?)\b", "Pembina"),
        (r"^(?:koordinator|koord\.?|koor\.?|koo\.?)\b", "Koordinator"),
        (r"^(?:eks?kul|ekstra|ekstrakurikuler|ekstrakulikuler|eskul|eksul)\b", "Pembina Ekskul"),
    ]
    for pat, prefix in patterns:
        if re.search(pat, s, flags=re.IGNORECASE):
            return prefix
    return "Pembina Ekskul"


def _ekstrak_aktivitas(jabatan: str) -> str:
    s = re.sub(r"\s+", " ", str(jabatan)).strip()
    patterns = [
        r"^(?:pembina|pemb\.?)\s+(?:eks?kul|ekstra|ekstrakurikuler|ekstrakulikuler|eskul|eksul|ekskula)\b\.?\s*",
        r"^(?:koordinator|koord\.?|koor\.?|koo\.?)\s+(?:eks?tra|ekskul|eksta|ektra)\b\.?\s*",
        r"^(?:pembina|pemb\.?)\s+",
        r"^(?:koordinator|koord\.?|koor\.?|koo\.?)\s+",
        r"^(?:eks?kul|ekstra|ekstrakurikuler|ekstrakulikuler|eskul|eksul)\b\.?\s*",
    ]
    for pat in patterns:
        s = re.sub(pat, "", s, flags=re.IGNORECASE)
    return s.strip(" -:;,.()") or "Kegiatan tidak disebutkan"


def _pisahkan_jabatan(
    raw: Any,
    known_checker: Optional[Any] = None,
    ekstra_checker: Optional[Any] = None,
    known_phrases: Optional[list[str]] = None,
) -> list[str]:
    """
    Split a multi-role cell with whole-reference priority and controlled '/' & ',' handling:
      - Prioritizes whole-string exact/compact match against RoleReference before splitting
      - Protects official '/' phrases (KKG/MGMP, Sarana/Prasarana) and longest-match reference phrases
      - Splits 'Pembina OSIS/MPK' into 'Pembina OSIS' and 'MPK'
      - Normalizes 'Pemb,Pramuka' -> 'Pembina Pramuka' and 'Pemb,Ekskul PMR' -> 'Pemb. Ekskul PMR'
      - Splits '/', '&', 'dan', 'serta', '.' only before recognized role/activity prefixes
      - Deduplicates identical split items preserving order
    """
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return ["Tidak Ada Jabatan Tambahan"]

    teks = unicodedata.normalize("NFKC", str(raw)).strip()
    if teks.casefold() in _PLACEHOLDER_ROLES:
        return ["Tidak Ada Jabatan Tambahan"]

    # Priority: exact whole-string match in RoleReference (e.g. 'Pemb. Ekskul Basket, Futsal')
    if known_checker and known_checker(teks):
        return [teks]

    # Protect longest-match known reference phrases containing ',' or '/'
    protected_phrases: list[tuple[str, str]] = []
    for idx_p, phrase in enumerate(known_phrases or []):
        pat = re.compile(re.escape(phrase), flags=re.IGNORECASE)
        if pat.search(teks):
            placeholder = f"__KNOWN_PHRASE_{idx_p}__"
            teks = pat.sub(placeholder, teks)
            protected_phrases.append((placeholder, phrase))

    token_kkg_mgmp = "__KKG_SLASH_MGMP__"
    token_sarana = "__SARANA_PRASARANA__"
    teks = re.sub(r"\bkkg\s*/\s*mgmp\b", token_kkg_mgmp, teks, flags=re.IGNORECASE)
    teks = re.sub(r"\bsarana\s*/\s*prasarana\b", token_sarana, teks, flags=re.IGNORECASE)
    teks = re.sub(r"^\s*\d+\s*[.)]?\s*", "", teks)

    # Specific comma-abbreviation fixes before comma splitting
    teks = re.sub(r"\bpemb\s*,\s*pramuka\b", "Pembina Pramuka", teks, flags=re.IGNORECASE)
    teks = re.sub(r"\bpemb\s*,\s*ekskul\s+pmr\b", "Pemb. Ekskul PMR", teks, flags=re.IGNORECASE)
    teks = re.sub(r"\bpemb\s*,\s*(?=[A-Za-z])", "Pemb. ", teks, flags=re.IGNORECASE)

    # Split 'Pembina OSIS/MPK' into two separate roles
    teks = re.sub(r"\b((?:pembina|pemb\.?|pem)\s+osis)\s*/\s*mpk\b", r"\1 | MPK", teks, flags=re.IGNORECASE)

    lookahead_with_phrases = r"(?:" + _AWAL_LOOKAHEAD + r"|__KNOWN_PHRASE_\d+__)"

    # Numbered items inside cell before a new role prefix
    teks = re.sub(r"\s+\d+\s*[.)]?\s*(?=" + lookahead_with_phrases + r")", " | ", teks, flags=re.IGNORECASE)
    # Conjunctions 'dan' / 'serta' only before a new role prefix
    teks = re.sub(r"\s+\b(?:dan|serta)\b\s+(?=" + lookahead_with_phrases + r")", " | ", teks, flags=re.IGNORECASE)
    # '&' and '/' only before a new role prefix
    teks = re.sub(r"\s*(?:&|/)\s*(?=" + lookahead_with_phrases + r")", " | ", teks, flags=re.IGNORECASE)
    # Period separator between two roles (without breaking Gr., Kep., Ka., Pemb., Koor., Koord., Koo., Angg.)
    teks = re.sub(
        r"(?<!\bgr)(?<!\bkep)(?<!\bka)(?<!\bpemb)(?<!\bkoord)(?<!\bkoor)(?<!\bkoo)(?<!\bangg)\s*\.\s*(?=" + lookahead_with_phrases + r")",
        " | ",
        teks,
        flags=re.IGNORECASE,
    )

    bagian = re.split(r"\s*(?:[,;|\n]+|\+)\s*", teks)
    hasil: list[str] = []

    def _restore_tokens(s: str) -> str:
        s = s.replace(token_kkg_mgmp, "KKG/MGMP").replace(token_sarana, "Sarana/Prasarana")
        for ph, orig in protected_phrases:
            s = s.replace(ph, orig)
        return s

    def _is_ekstra(item_str: str) -> bool:
        if ekstra_checker:
            return bool(ekstra_checker(item_str))
        return _classify_by_regex(item_str) == "EKSKUL"

    for item in bagian:
        item = _restore_tokens(item)
        item = re.sub(r"^\s*\d+\s*[.)]?\s*", "", item).strip()
        if not item or item.casefold() in _PLACEHOLDER_ROLES:
            continue

        # Multi-activity extracurricular separated by '/' (unless exact item is already known)
        if "/" in item and not (known_checker and known_checker(item)) and _is_ekstra(item):
            sub_aktivitas = [p.strip() for p in item.split("/") if p.strip()]
            if len(sub_aktivitas) > 1:
                hasil.append(sub_aktivitas[0])
                pref = _prefiks_ekstrakurikuler(sub_aktivitas[0])
                for akt in sub_aktivitas[1:]:
                    hasil.append(f"{pref} {akt}".strip())
                continue

        if _POLA_AWAL_JABATAN.match(item) or (known_checker and known_checker(item)):
            hasil.append(item)
        elif hasil and _is_ekstra(hasil[-1]):
            pref = _prefiks_ekstrakurikuler(hasil[-1])
            hasil.append(f"{pref} {item}".strip())
        elif hasil:
            hasil[-1] = f"{hasil[-1]} {item}".strip()
        else:
            hasil.append(item)

    def _split_adjacent_known(token: str) -> list[str]:
        if not known_checker or known_checker(token):
            return [token]
        words = token.split()
        for split_idx in range(len(words) - 1, 0, -1):
            left = " ".join(words[:split_idx]).strip()
            right = " ".join(words[split_idx:]).strip()
            if known_checker(left) and known_checker(right):
                return _split_adjacent_known(left) + _split_adjacent_known(right)
        return [token]

    hasil_split: list[str] = []
    for item in hasil:
        hasil_split.extend(_split_adjacent_known(item))

    hasil_unik: list[str] = []
    sudah_ada: set[str] = set()
    for item in hasil_split:
        cleaned = re.sub(r"\s+", " ", item).strip(" ,;|")
        k = _norm_space(cleaned)
        if cleaned and k not in sudah_ada:
            hasil_unik.append(cleaned)
            sudah_ada.add(k)

    return hasil_unik or ["Tidak Ada Jabatan Tambahan"]


def _split_jabatan(raw: str) -> list[str]:
    """Split a jabatan string using Cell 6 context-aware rules."""
    return _pisahkan_jabatan(raw)


def _normalize_jabatan(
    raw: str,
    ref_map: dict[str, str],
    compact_ref: Optional[dict[str, str]] = None,
    alias_map: Optional[dict[str, str]] = None,
    compact_alias: Optional[dict[str, str]] = None,
    category_map: Optional[dict[str, str]] = None,
    posisi_map: Optional[dict[str, str]] = None,
    known_phrases: Optional[list[str]] = None,
) -> tuple[list[str], list[str], list[str], list[str], dict[str, int]]:
    """
    Normalization pipeline mapped to user's uploaded RoleReferences & RoleAliases:
      Priority 1: Exact / compact match in RoleReference (REFERENSI PENGGUNA)
      Priority 2: RoleAlias / placeholder default (ALIAS PENGGUNA)
      Priority 3: Abbreviation expansion + regex classification mapped to matching RoleReference (ATURAN REGEX)
      Fallback  : Flag as unmapped for Admin review (BELUM TERPETAKAN)

    Returns:
      normalized_display — list of Posisi Detail names (fallback to matched raw name)
      matched_refs       — list of matched RoleReference.nama_jabatan (raw) for equivalence lookup
      unmapped           — list of unmapped tokens for Perlu Ditinjau
      tokens             — split tokens
      source_counts      — counts by matching source
    """
    cref = compact_ref or {}
    amap = alias_map or {}
    calias = compact_alias or {}
    catmap = category_map or {}
    pmap = posisi_map or {}

    def _lookup_direct(tok: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
        """Returns (resolved_raw_ref_name, source_tag, regex_cat_if_any)."""
        k = _norm_space(tok)
        ck = _norm_compact(tok)

        # Manual admin alias overrides first (if present in RoleAlias)
        if k in amap and amap[k] != ref_map.get(k):
            return amap[k], "ALIAS PENGGUNA", None
        if ck and ck in calias:
            return calias[ck], "ALIAS PENGGUNA", None

        # Priority 1: Exact / compact match in user's RoleReference
        if k in ref_map:
            return ref_map[k], "REFERENSI PENGGUNA", None
        if ck and ck in cref:
            return cref[ck], "REFERENSI PENGGUNA", None

        # Default alias / placeholder
        if k in amap:
            return amap[k], "ALIAS PENGGUNA", None

        return None, None, None

    def _is_known_token(tok: str) -> bool:
        name, _, _ = _lookup_direct(tok)
        return name is not None

    def _is_ekstra_token(tok: str) -> bool:
        name, _, _ = _lookup_direct(tok)
        if name:
            return "ekstrakurikuler" in name.casefold() or "ekskul" in name.casefold()
        return _classify_by_regex(tok) == "EKSKUL"

    tokens = _pisahkan_jabatan(
        raw,
        known_checker=_is_known_token,
        ekstra_checker=_is_ekstra_token,
        known_phrases=known_phrases,
    )
    normalized_display: list[str] = []
    matched_refs: list[str] = []
    unmapped: list[str] = []
    seen_task_keys: set[str] = set()
    source_counts = {"REFERENSI PENGGUNA": 0, "ALIAS PENGGUNA": 0, "ATURAN REGEX": 0}

    for tok in tokens:
        if not tok:
            continue

        resolved, source, cat = _lookup_direct(tok)
        if not resolved:
            cat = _classify_by_regex(tok)
            if cat and cat in catmap:
                resolved = catmap[cat]
                source = "ATURAN REGEX"

        if resolved:
            display_name = pmap.get(_norm_space(resolved), resolved)
            if cat == "EKSKUL" or "ekstrakurikuler" in resolved.casefold() or "ekskul" in resolved.casefold():
                # Preserve distinct extracurricular activities if they have distinct Posisi Detail
                task_key = "JABATAN::" + _norm_space(display_name)
                if display_name == resolved:
                    akt_key = _norm_space(_ekstrak_aktivitas(tok))
                    if akt_key and akt_key != "kegiatan tidak disebutkan":
                        task_key = "EKSTRA::" + akt_key
            else:
                task_key = "JABATAN::" + _norm_space(display_name)

            if task_key not in seen_task_keys:
                normalized_display.append(display_name)
                matched_refs.append(resolved)
                seen_task_keys.add(task_key)
                if source in source_counts:
                    source_counts[source] += 1
        else:
            if tok not in unmapped:
                unmapped.append(tok)

    return normalized_display, matched_refs, unmapped, tokens, source_counts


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

        # --- remove rows where Ket:Pensiun/Mutasi/MD is filled ---
        ket_col = _find_ket_pensiun_col(df)
        n_pensiun_mutasi_md = 0
        if ket_col:
            ket_vals = df[ket_col].astype(str).str.strip()
            empty_placeholders = {"", "nan", "NaN", "None", "-", "--", "—"}
            pensiun_mask = ~ket_vals.isin(empty_placeholders)
            n_pensiun_mutasi_md = int(pensiun_mask.sum())
            if n_pensiun_mutasi_md > 0:
                excluded_rows.extend(
                    df[pensiun_mask]
                    .assign(_exclude_reason="Terisi keterangan Pensiun/Mutasi/MD")
                    .to_dict(orient="records")
                )
                df = df[~pensiun_mask].copy()

        # --- validate Jumlah Jam Mengajar/Minggu ---
        n_cleaned_jam_format = 0

        def parse_jam(val):
            nonlocal n_cleaned_jam_format
            if val is None or val == "" or val == "nan":
                return None
            s = str(val).strip()
            s, had_jam_unit = _strip_jam_unit(s)
            s = s.replace(",", ".")
            try:
                v = float(s)
                if had_jam_unit:
                    n_cleaned_jam_format += 1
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

        # --- clean Jabatan Tambahan format "<angka> jam" -> "<angka>" ---
        n_cleaned_jabatan_jam = 0
        if COL_JABATAN in df.columns:
            cleaned_jab_vals = []
            for raw_val in df[COL_JABATAN]:
                s = "" if raw_val is None else str(raw_val).strip()
                if s and s.lower() != "nan":
                    cleaned_val, changed = _strip_jam_unit(s)
                    if changed:
                        n_cleaned_jabatan_jam += 1
                    cleaned_jab_vals.append(cleaned_val)
                else:
                    cleaned_jab_vals.append(s if s.lower() != "nan" else "")
            df[COL_JABATAN] = cleaned_jab_vals

        # --- merge duplicate rows by (Nama Guru SMA, Nama Sekolah SMA) ---
        df, merged_dup_info, n_merged_dup_rows = _merge_duplicate_nama_sekolah(df)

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
            "n_pensiun_mutasi_md": n_pensiun_mutasi_md,
            "n_merged_dup_groups": len(merged_dup_info),
            "n_merged_dup_rows": n_merged_dup_rows,
            "n_invalid_jam": n_invalid_jam,
            "n_cleaned_jam_format": n_cleaned_jam_format,
            "n_cleaned_jabatan_jam": n_cleaned_jabatan_jam,
            "n_missing_identity": n_missing_identity,
            "n_empty_jabatan": n_empty_jabatan,
            "jabatan_confirmed": jabatan_confirmed,
            "n_excluded": len(excluded_rows),
            "excluded_preview": [_safe_json(r) for r in excluded_rows[:50]],
            "merged_duplicates": merged_dup_info,
            "potential_duplicates": [],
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

        ref_map, compact_ref, alias_map, compact_alias, category_map, posisi_map, known_phrases = _build_lookup_maps(db)

        norm_rows = []
        all_unmapped = {}   # {token_lower: {"raw": token, "count": N, "examples": [...]}}
        auto_matched_roles: set[str] = set()
        total_sources = {"REFERENSI PENGGUNA": 0, "ALIAS PENGGUNA": 0, "ATURAN REGEX": 0}

        for _, row in df.iterrows():
            raw_jabatan = str(row.get(COL_JABATAN, "") or "").strip()
            normalized, matched_refs, unmapped, tokens, src_counts = _normalize_jabatan(
                raw_jabatan,
                ref_map=ref_map,
                compact_ref=compact_ref,
                alias_map=alias_map,
                compact_alias=compact_alias,
                category_map=category_map,
                posisi_map=posisi_map,
                known_phrases=known_phrases,
            )
            for k, cnt in src_counts.items():
                total_sources[k] += cnt
            for matched_raw in matched_refs:
                if _norm_space(matched_raw) in ref_map:
                    auto_matched_roles.add(posisi_map.get(_norm_space(matched_raw), matched_raw))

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
                "jabatan_ref_matched": " | ".join(matched_refs),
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
            "n_auto_matched_refs": len(auto_matched_roles),
            "source_counts": total_sources,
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

        # Preserve previous equivalence.csv for comparison / audit before recalculation
        out_path = _step_path(analysis_id, "equivalence")
        prev_df = None
        prev_formula_ver = analysis.equivalence_formula_version or "v1_flat_sum"
        if out_path.exists():
            try:
                prev_df = pd.read_csv(out_path)
                backup_path = _processed_dir(analysis_id) / "equivalence_prev_backup.csv"
                if prev_formula_ver != EQUIVALENCE_FORMULA_VERSION and not backup_path.exists():
                    shutil.copy2(out_path, backup_path)
            except Exception:
                prev_df = None

        # Snapshot active role references including category & position detail
        refs = db.query(RoleReference).filter(RoleReference.is_active == True).all()
        ref_lookup = {
            _norm_space(r.nama_jabatan): {
                "nama_jabatan": r.nama_jabatan,
                "jam_ekuivalen": float(r.jam_ekuivalen),
                "kategori_jabatan": r.kategori_jabatan,
                "posisi_detail": r.posisi_detail,
            }
            for r in refs
        }
        raw_snapshot = {
            r.nama_jabatan: {
                "jam_ekuivalen": float(r.jam_ekuivalen),
                "kategori_jabatan": r.kategori_jabatan,
                "posisi_detail": r.posisi_detail,
            }
            for r in refs
        }
        seen_norm_snap: dict[str, dict] = {}
        for r in refs:
            pos = str(r.posisi_detail or "").strip()
            norm_name = pos if pos and pos.lower() != "gpk_verified" else r.nama_jabatan
            key = _norm_space(norm_name)
            if key not in seen_norm_snap:
                seen_norm_snap[key] = {
                    "posisi_detail": norm_name,
                    "jam_ekuivalen": float(r.jam_ekuivalen),
                    "kategori_jabatan": r.kategori_jabatan,
                }
        ref_snapshot = {
            "version": 2,
            "raw_refs": raw_snapshot,
            "normalized_refs": list(seen_norm_snap.values()),
        }

        equiv_rows = []
        missing_refs: dict[str, int] = {}
        unclassified_refs: dict[str, int] = {}
        multiple_special_examples: list[dict] = []
        gpk_examples: list[dict] = []
        n_no_jabatan = 0
        n_one_jabatan = 0
        n_multi_jabatan = 0
        n_calculable = 0
        n_with_khusus = 0
        n_with_guru_wali = 0
        n_capped_lainnya = 0
        n_multiple_special = 0
        n_gpk_review = 0

        for _, row in df.iterrows():
            # Use jabatan_ref_matched (raw ref name) for lookup; fallback to jabatan_normalized for legacy runs
            matched_str = str(row.get("jabatan_ref_matched", "") or "").strip()
            norm_str = str(row.get("jabatan_normalized", "") or "").strip()
            lookup_str = matched_str if matched_str else norm_str
            tok_str = str(row.get("jabatan_tokens", "") or "")
            norm_list = [n.strip() for n in lookup_str.split("|") if n.strip()]
            tok_list = [t.strip() for t in tok_str.split("|") if t.strip()]

            calc = calculate_total_equivalence(norm_list, ref_lookup, raw_tokens=tok_list)

            if calc["is_no_jabatan"]:
                n_no_jabatan += 1
            else:
                if calc["role_count"] == 1:
                    n_one_jabatan += 1
                else:
                    n_multi_jabatan += 1
                if not calc["has_missing_ref"] and not calc["has_unclassified"]:
                    n_calculable += 1

            for m_ref in calc["missing_refs"]:
                missing_refs[m_ref] = missing_refs.get(m_ref, 0) + 1
            for u_ref in calc["unclassified_roles"]:
                unclassified_refs[u_ref] = unclassified_refs.get(u_ref, 0) + 1

            if calc["he_khusus"] > 0:
                n_with_khusus += 1
            if calc["has_guru_wali"]:
                n_with_guru_wali += 1
            if calc["is_capped"]:
                n_capped_lainnya += 1
            if calc["has_multiple_special"]:
                n_multiple_special += 1
                if len(multiple_special_examples) < 20:
                    multiple_special_examples.append({
                        "nama": str(row.get(COL_NAMA, "-")),
                        "sekolah": str(row.get(COL_SEKOLAH, "-")),
                        "jabatan_khusus": calc["jabatan_khusus_list"],
                        "he_khusus": calc["he_khusus"],
                    })
            if calc["has_gpk_review"]:
                n_gpk_review += 1
                if len(gpk_examples) < 20:
                    gpk_examples.append({
                        "nama": str(row.get(COL_NAMA, "-")),
                        "sekolah": str(row.get(COL_SEKOLAH, "-")),
                        "gpk": calc["gpk_list"],
                    })

            equiv_rows.append({
                "Jabatan Khusus": " + ".join(calc["jabatan_khusus_list"]) if calc["jabatan_khusus_list"] else "-",
                "he_khusus": calc["he_khusus"],
                "Guru Wali": "Ada" if calc["has_guru_wali"] else "Tidak",
                "he_guru_wali": calc["he_guru_wali"],
                "Jabatan Tambahan Lainnya": " + ".join(calc["jabatan_lainnya_list"]) if calc["jabatan_lainnya_list"] else "-",
                "he_lainnya_raw": calc["he_lainnya_raw"],
                "he_lainnya_capped": calc["he_lainnya_capped"],
                "he_gpk": calc["he_gpk"],
                "Jam Ekuivalen Tugas Tambahan": calc["he_total"],
                "jam_ekuivalen_rumus": calc["formula_breakdown"],
                "jam_ekuivalen_detail": calc["detail_text"],
                "jam_ekuivalen_komponen": json.dumps([_safe_json(d) for d in calc["components"]]),
                "is_capped": calc["is_capped"],
                "has_missing_ref": calc["has_missing_ref"],
                "has_unclassified": calc["has_unclassified"],
                "has_multiple_special": calc["has_multiple_special"],
                "has_gpk_review": calc["has_gpk_review"],
            })

        equiv_df = pd.DataFrame(equiv_rows)
        # Drop any pre-existing equivalence columns if re-running on an already-enriched frame
        drop_dups = [c for c in equiv_df.columns if c in df.columns]
        if drop_dups:
            df = df.drop(columns=drop_dups)
        result_df = pd.concat([df.reset_index(drop=True), equiv_df.reset_index(drop=True)], axis=1)
        result_df.to_csv(out_path, index=False)

        # Build comparison vs previous run if prev_df existed
        comparison = None
        if prev_df is not None and "Jam Ekuivalen Tugas Tambahan" in prev_df.columns and len(prev_df) == len(result_df):
            old_series = pd.to_numeric(prev_df["Jam Ekuivalen Tugas Tambahan"], errors="coerce")
            new_series = pd.to_numeric(result_df["Jam Ekuivalen Tugas Tambahan"], errors="coerce")
            valid_pair = old_series.notna() & new_series.notna()
            changed_mask = valid_pair & (np.abs(new_series - old_series) > 1e-6)
            changed_examples = []
            for idx_row in result_df.index[changed_mask][:30]:
                ov = float(old_series.loc[idx_row])
                nv = float(new_series.loc[idx_row])
                changed_examples.append({
                    "nama": str(result_df.loc[idx_row, COL_NAMA]) if COL_NAMA in result_df.columns else "-",
                    "sekolah": str(result_df.loc[idx_row, COL_SEKOLAH]) if COL_SEKOLAH in result_df.columns else "-",
                    "jabatan": str(result_df.loc[idx_row, COL_JABATAN]) if COL_JABATAN in result_df.columns else "-",
                    "jam_lama": ov,
                    "jam_baru": nv,
                    "selisih": round(nv - ov, 2),
                    "rumus_baru": str(result_df.loc[idx_row, "jam_ekuivalen_rumus"]),
                })
            comparison = {
                "has_previous": True,
                "previous_formula": prev_formula_ver,
                "new_formula": EQUIVALENCE_FORMULA_VERSION,
                "n_total": int(valid_pair.sum()),
                "n_changed": int(changed_mask.sum()),
                "n_unchanged": int((valid_pair & ~changed_mask).sum()),
                "old_mean": float(old_series[valid_pair].mean()) if valid_pair.any() else None,
                "new_mean": float(new_series[valid_pair].mean()) if valid_pair.any() else None,
                "diff_mean": float((new_series[valid_pair] - old_series[valid_pair]).mean()) if valid_pair.any() else None,
                "changed_examples": changed_examples,
            }
            with open(_processed_dir(analysis_id) / "equivalence_comparison.json", "w", encoding="utf-8") as cf:
                json.dump(_safe_json(comparison), cf, ensure_ascii=False, indent=2)

        # save snapshot
        snap_path = _processed_dir(analysis_id) / "ref_snapshot.json"
        with open(snap_path, "w") as f:
            json.dump(ref_snapshot, f, ensure_ascii=False, indent=2)

        # Record formula version on analysis
        analysis.equivalence_formula_version = EQUIVALENCE_FORMULA_VERSION
        analysis.equivalence_formula_text = EQUIVALENCE_FORMULA_TEXT
        db.commit()

        needs_review = (
            len(missing_refs) > 0
            or len(unclassified_refs) > 0
            or n_multiple_special > 0
            or n_gpk_review > 0
        )
        calculable_data = result_df[result_df["Jam Ekuivalen Tugas Tambahan"].notna()]
        jam_vals = calculable_data["Jam Ekuivalen Tugas Tambahan"].astype(float)

        summary = {
            "rows_in": rows_in,
            "rows_out": len(result_df),
            "formula_version": EQUIVALENCE_FORMULA_VERSION,
            "formula_text": EQUIVALENCE_FORMULA_TEXT,
            "n_calculable": n_calculable + n_no_jabatan,
            "n_no_jabatan": n_no_jabatan,
            "n_one_jabatan": n_one_jabatan,
            "n_multi_jabatan": n_multi_jabatan,
            "n_with_khusus": n_with_khusus,
            "n_with_guru_wali": n_with_guru_wali,
            "n_capped_lainnya": n_capped_lainnya,
            "n_multiple_special": n_multiple_special,
            "multiple_special_examples": multiple_special_examples,
            "n_gpk_review": n_gpk_review,
            "gpk_examples": gpk_examples,
            "n_missing_refs": len(missing_refs),
            "missing_refs": [{"jabatan": k, "count": v} for k, v in missing_refs.items()],
            "n_unclassified": len(unclassified_refs),
            "unclassified_roles": [{"jabatan": k, "count": v} for k, v in unclassified_refs.items()],
            "ref_snapshot": ref_snapshot,
            "jam_min": float(jam_vals.min()) if len(jam_vals) > 0 else None,
            "jam_max": float(jam_vals.max()) if len(jam_vals) > 0 else None,
            "jam_mean": float(jam_vals.mean()) if len(jam_vals) > 0 else None,
            "comparison": comparison,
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
    try:
        equiv_sum = json.loads(equiv_step.summary_json or "{}")
    except Exception:
        equiv_sum = {}
    if equiv_sum.get("n_missing_refs", 0) > 0 or equiv_sum.get("n_unclassified", 0) > 0:
        raise ValueError(
            "Masih terdapat jabatan tanpa referensi atau belum memiliki kategori jabatan. "
            "Lengkapi pada Data Konversi Jabatan Tambahan lalu jalankan ulang Tahap Perhitungan Jam Ekuivalensi."
        )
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
    """Mark all steps after `after_step` as pending (invalidated) and clear final.csv if stale."""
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

    if PreprocessingStepEnum.standardize in downstream:
        final_file = _processed_dir(analysis_id) / "final.csv"
        if final_file.exists():
            final_file.unlink(missing_ok=True)
        analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
        if analysis and analysis.status == AnalysisStatusEnum.completed:
            analysis.status = AnalysisStatusEnum.running
            analysis.completed_at = None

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
