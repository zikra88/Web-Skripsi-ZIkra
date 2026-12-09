"""
Categorized Equivalence Calculation Service for Teacher Additional Duties.

Implements the official research / regulatory formula:
    HE_total = HE_khusus + HE_guru_wali + min(6, HE_lainnya)

References:
  - Permendikdasmen No. 11 Tahun 2025 (Pasal 10, Pasal 11, Pasal 15)
  - Kepmendikdasmen No. 221/P/2025 (Bagian D.1 & D.2)

Role Categories:
  1. jabatan_khusus  : Wakil Kepala Satuan Pendidikan, Ketua Program Keahlian,
                       Kepala Perpustakaan, Kepala Laboratorium, Kepala Bengkel,
                       Kepala Unit Produksi/Teaching Factory (12 jam/minggu, no 6-hour cap)
  2. guru_wali       : Guru Wali (2 jam/minggu, separate from Wali Kelas and no 6-hour cap)
  3. jabatan_lainnya : Wali Kelas, Pembina OSIS, Pembina Ekstrakurikuler, Guru Piket,
                       Koordinator P5/PBP/Projek, PKG, PKB, TPPK, BKK, LSP-P1, KKG/MGMP, etc.
                       (accumulated sum capped at 6 jam/minggu)
  4. gpk_khusus      : Guru Pembimbing Khusus (6 jam for Guru Pendidikan Khusus when verified;
                       never placed in 12-hour Jabatan Khusus or 6-hour capped Jabatan Lainnya)
"""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Optional

# ─────────────────────── constants ──────────────────────────────

ROLE_CATEGORIES = (
    "jabatan_khusus",
    "guru_wali",
    "jabatan_lainnya",
    "gpk_khusus",
)

CATEGORY_LABELS = {
    "jabatan_khusus":  "Jabatan Khusus",
    "guru_wali":       "Guru Wali",
    "jabatan_lainnya": "Jabatan Tambahan Lainnya",
    "gpk_khusus":      "Guru Pembimbing Khusus (GPK)",
}

EQUIVALENCE_FORMULA_VERSION = "v2_separated_cap6"
EQUIVALENCE_FORMULA_TEXT    = "HE_total = HE_khusus + HE_guru_wali + min(6, HE_lainnya)"
OTHER_ROLES_MAX_HOURS       = 6.0


def _norm_text(val: Any) -> str:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return ""
    s = unicodedata.normalize("NFKC", str(val)).casefold()
    return re.sub(r"\s+", " ", s).strip()


def normalize_category_input(raw: Any) -> Optional[str]:
    """Normalize user/Excel input into one of ROLE_CATEGORIES or None."""
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return None
    s = _norm_text(raw)
    if not s or s in {"-", "nan", "none", "null", "belum diklasifikasikan"}:
        return None

    mapping = {
        "jabatan_khusus":          "jabatan_khusus",
        "jabatan khusus":          "jabatan_khusus",
        "khusus":                  "jabatan_khusus",
        "guru_wali":               "guru_wali",
        "guru wali":               "guru_wali",
        "jabatan_lainnya":         "jabatan_lainnya",
        "jabatan lainnya":         "jabatan_lainnya",
        "jabatan tambahan lainnya":"jabatan_lainnya",
        "lainnya":                 "jabatan_lainnya",
        "lain":                    "jabatan_lainnya",
        "gpk_khusus":              "gpk_khusus",
        "gpk khusus":              "gpk_khusus",
        "gpk":                     "gpk_khusus",
        "guru pembimbing khusus":  "gpk_khusus",
    }
    return mapping.get(s)


# ─────────────────────── structured classification ──────────────

def classify_role_reference_category(
    nama_jabatan: str,
    jam_ekuivalen: Optional[float] = None,
) -> Optional[str]:
    """
    Classify a RoleReference name into one of:
      'jabatan_khusus', 'guru_wali', 'jabatan_lainnya', 'gpk_khusus', or None (needs Admin review).
    Uses structured patterns (never conflates Guru Wali with Wali Kelas,
    or Kepala Sekolah with Wakil Kepala Sekolah, or Pembina Ekskul/Wali Kelas with Jabatan Khusus).
    """
    teks = _norm_text(nama_jabatan)
    if not teks:
        return None

    # Expand common abbreviations safely (do NOT match prefixes inside full words like 'kepala' or 'pembina')
    expanded = re.sub(r"\bgr(?:\.\s*|\b\s+)", "guru ", teks)
    expanded = re.sub(r"\b(?:koord|koor|koo|kkord)(?:\.\s*|\b\s+)", "koordinator ", expanded)
    expanded = re.sub(r"\bpemb(?:\.\s*|\b\s+)", "pembina ", expanded)
    expanded = re.sub(r"\b(?:ka|kep)(?:\.\s*|\b\s+)", "kepala ", expanded)
    expanded = re.sub(r"\s+", " ", expanded).strip()

    # 1. Explicit placeholder -> jabatan_lainnya (0 jam)
    if expanded in {"tidak ada jabatan tambahan", "tidak ada jabatan", "tidak ada", "-"}:
        return "jabatan_lainnya"

    # 2. Guru Pembimbing Khusus (GPK) — distinct from 12-hour Jabatan Khusus & 6-hour capped Jabatan Lainnya
    if (
        "guru pembimbing khusus" in expanded
        or re.search(r"\bgpk\b", expanded)
        or (re.search(r"\bpembimbing\s+khusus\b", expanded) and "inklusi" not in expanded)
    ):
        return "gpk_khusus"

    # 3. Guru Wali (must be checked BEFORE Wali Kelas, NEVER merged with Wali Kelas)
    if re.search(r"\bguru\s+wali\b", expanded):
        return "guru_wali"

    # 4. Jabatan Khusus (Bagian D.1 — 12 jam):
    #    - Wakil Kepala Satuan Pendidikan / Sekolah / Wakasek / Waka
    #    - Ketua Program Keahlian / Kompetensi Keahlian / Kaprodi
    #    - Kepala Perpustakaan
    #    - Kepala Laboratorium
    #    - Kepala Bengkel
    #    - Kepala Unit Produksi / Teaching Factory / TEFA
    if (
        re.search(r"\b(?:wakasis|wakakur|wakasek|waka|wakahumas|wakepsek|wasarpras)\b", expanded)
        or "wakil kepala" in expanded
        or "wakil kepsek" in expanded
        or re.search(
            r"\bwakil\s+(?:(?:bid\.?|bidang)\s+)?(?:kesiswaan|kurikulum|sarpras|sapras|sarana|prasarana|humas)\b",
            expanded,
        )
    ):
        return "jabatan_khusus"

    if (
        "ketua program keahlian" in expanded
        or "ketua kompetensi keahlian" in expanded
        or re.search(r"\bkaprog\b|\bkaprodi\b", expanded)
    ):
        return "jabatan_khusus"

    if (
        re.search(r"\bkapus\b", expanded)
        or re.search(r"\bkepala\s*(?:perpustakaan|perpusatakaan|perpus|pustaka)\b", expanded)
    ):
        return "jabatan_khusus"

    if (
        re.search(r"\bkalab\b", expanded)
        or re.search(r"\bkepala\s*(?:laboratorium|labor|labo|lab)\b", expanded)
    ):
        return "jabatan_khusus"

    if (
        re.search(r"\bkabeng\b", expanded)
        or re.search(r"\bkepala\s*bengkel\b", expanded)
    ):
        return "jabatan_khusus"

    if (
        "unit produksi" in expanded
        or "teaching factory" in expanded
        or re.search(r"\btefa\b", expanded)
    ) and ("kepala" in expanded or "tefa" in expanded):
        return "jabatan_khusus"

    # Kepala Sekolah is NOT a Wakil Kepala Sekolah -> leave unclassified for Admin verification
    # unless explicitly categorized in DB
    if re.search(r"\bkepsek\b|\bkepala sekolah\b", expanded) and "wakil" not in expanded:
        return None

    # 5. Jabatan Tambahan Lainnya (Pasal 11 & Bagian D.2 — capped at 6 jam)
    other_patterns = [
        r"\bwali\s+kelas\b|\bwalas\b|\bwalikelas\b|\bwals\b",
        r"\b(?:osis|mpk)\b",
        r"\b(?:ekskul|ekstra|ekstrakurikuler|ekstrakulikuler|eskul|eksul|ekskula)\b",
        r"\b(?:pramuka|pmr|uks|korsik|passusbra|tahfiz|tahfizh|olimpiade|olipiade|olompide|olimpide|osn|fl3sn|fls3n|o2sn|ldbi|podcast|tari|silat|silek|basket|volly|voli|futsal|kewirausahaan|jurnalistik|english|coding|fashion|duta pustaka|majalah sekolah)\b",
        r"\b(?:p5|pbp|kokurikuler)\b",
        r"\b(?:koordinator|kepala)\s+(?:pembelajaran\s+berbasis\s+)?(?:projek|proyek)\b",
        r"pengelolaan\s+kinerja\s+guru|\bpkg\b",
        r"pengembangan\s+kompetensi|\bpkb\b|\bkp\.?\s*kopentensi\b",
        r"pendidikan\s+inklusi|\bpem\s+pend\s+inklusi\b",
        r"\btppk\b",
        r"\bpiket\b",
        r"\bbkk\b|bursa\s+kerja\s+khusus",
        r"\blsp[\s\-]*p1\b|lembaga\s+sertifikasi\s+profesi",
        r"kepanitiaan|panitia|pesantren\s+ramadhan|wrk",
        r"organisasi\s+bidang\s+pendidikan|organisasi\s+kemasyarakatan|organisasi\s+pemerintahan",
        r"\btutor\b|pendidikan\s+kesetaraan",
        r"instruktur|narasumber|fasilitator",
        r"\b(?:kkg|mgmp)\b",
        r"bendahara\s+bos",
        r"^pembina\b",
        r"^koordinator\b",
    ]
    for pat in other_patterns:
        if re.search(pat, expanded):
            return "jabatan_lainnya"

    # Ambiguous / unrecognized role name -> None (Admin must review & classify)
    return None


def special_role_group_key(nama_jabatan: str) -> str:
    """
    Return a canonical deduplication group key for Jabatan Khusus so two spellings
    of the same special position (e.g. 'Wakil Kepala Sekolah' and 'Waka Kurikulum')
    are never counted twice on a single teacher.
    """
    t = _norm_text(nama_jabatan)
    if (
        re.search(r"\b(?:wakasis|wakakur|wakasek|waka|wakahumas|wakepsek|wasarpras)\b", t)
        or "wakil kepala" in t
        or "wakil kepsek" in t
        or re.search(r"\bwakil\s+(?:(?:bid\.?|bidang)\s+)?(?:kesiswaan|kurikulum|sarpras|sapras|sarana|prasarana|humas)\b", t)
    ):
        return "KHUSUS::WAKIL_KEPALA_SATUAN_PENDIDIKAN"

    if "program keahlian" in t or "kompetensi keahlian" in t or re.search(r"\bkaprog\b|\bkaprodi\b", t):
        return "KHUSUS::KETUA_PROGRAM_KEAHLIAN"

    if re.search(r"\bkapus\b", t) or re.search(r"\b(?:ka|kep|kepala)\.?\s*(?:perpustakaan|perpusatakaan|perpus|pustaka)\b", t):
        return "KHUSUS::KEPALA_PERPUSTAKAAN"

    if re.search(r"\bkalab\b", t) or re.search(r"\b(?:ka|kep|kepala)\.?\s*(?:laboratorium|labor|labo|lab)\b", t):
        return "KHUSUS::KEPALA_LABORATORIUM"

    if re.search(r"\bkabeng\b", t) or re.search(r"\b(?:ka|kep|kepala)\.?\s*bengkel\b", t):
        return "KHUSUS::KEPALA_BENGKEL"

    if "unit produksi" in t or "teaching factory" in t or re.search(r"\btefa\b", t):
        return "KHUSUS::KEPALA_UNIT_PRODUKSI_TEFA"

    return "KHUSUS::" + t


def _ekstrak_rombel(raw_text: str) -> tuple[int, bool]:
    """Extract number of rombel (1..3) for Koordinator Pembelajaran Berbasis Projek."""
    teks = _norm_text(raw_text)
    m = re.search(r"(\d+)\s*(?:rombel|rombongan\s+belajar)", teks)
    if m:
        return max(1, min(int(m.group(1)), 3)), True
    kelas = re.findall(r"\b(?:kelas\s+)?(?:xii|xi|x)\s*[a-z](?:\s*\d+)?\b", teks, flags=re.IGNORECASE)
    uniq = list(dict.fromkeys(re.sub(r"\s+", " ", x).strip() for x in kelas))
    if uniq:
        return max(1, min(len(uniq), 3)), True
    return 1, False


def _is_per_rombel_role(jabatan_name: str, posisi_detail: Optional[str] = None) -> bool:
    if posisi_detail and "per_rombel" in posisi_detail.lower():
        return True
    t = _norm_text(jabatan_name)
    return (
        "pembelajaran berbasis projek" in t
        or "koordinator projek" in t
        or "koord projek" in t
        or re.search(r"\b(?:p5|pbp|kokurikuler)\b", t) is not None
    )


def _fmt_hours(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.2f}".rstrip("0").rstrip(".")


# ─────────────────────── modular component calculators ──────────

def calculate_special_role_equivalence(special_items: list[dict]) -> dict:
    """
    Calculate HE_khusus:
      - No 6-hour cap applied.
      - Duplicate variants of the same special role group are counted only once.
      - Flags has_multiple_special=True if >1 distinct Jabatan Khusus are present.
    """
    unique_items: list[dict] = []
    seen_groups: set[str] = set()
    for item in special_items:
        gkey = special_role_group_key(item["jabatan"])
        if gkey in seen_groups:
            continue
        seen_groups.add(gkey)
        unique_items.append(item)

    he_khusus = float(sum(float(x["jam"]) for x in unique_items))
    has_multiple = len(unique_items) > 1

    if unique_items:
        detail = " + ".join(f"{x['jabatan']} ({_fmt_hours(x['jam'])})" for x in unique_items)
        if len(unique_items) == 1:
            detail = f"{unique_items[0]['jabatan']} = {_fmt_hours(he_khusus)} jam"
        else:
            detail = f"{detail} = {_fmt_hours(he_khusus)} jam"
    else:
        detail = "Tidak ada = 0 jam"

    return {
        "roles": unique_items,
        "he_khusus": he_khusus,
        "has_multiple_special": has_multiple,
        "detail_text": detail,
    }


def calculate_guru_wali_equivalence(guru_wali_items: list[dict]) -> dict:
    """
    Calculate HE_guru_wali:
      - Independent of Wali Kelas and never subject to the 6-hour cap.
      - Counted at most once per teacher (reference value, standard 2 jam).
    """
    if not guru_wali_items:
        return {
            "has_guru_wali": False,
            "roles": [],
            "he_guru_wali": 0.0,
            "detail_text": "Tidak = 0 jam",
        }

    chosen = guru_wali_items[0]
    he_gw = float(chosen["jam"])
    return {
        "has_guru_wali": True,
        "roles": [chosen],
        "he_guru_wali": he_gw,
        "detail_text": f"{chosen['jabatan']} = {_fmt_hours(he_gw)} jam",
    }


def calculate_other_role_equivalence(
    other_items: list[dict],
    cap: float = OTHER_ROLES_MAX_HOURS,
) -> dict:
    """
    Calculate HE_lainnya_raw and HE_lainnya = min(cap, HE_lainnya_raw):
      - All other additional duties (including Wali Kelas) are summed BEFORE capping.
      - Maximum cap of 6 hours applies strictly to the combined sum.
    """
    he_raw = float(sum(float(x["jam"]) for x in other_items))
    he_capped = min(float(cap), he_raw)
    is_capped = he_raw > float(cap)

    if other_items:
        parts = " + ".join(f"{x['jabatan']} ({_fmt_hours(x['jam'])})" for x in other_items)
        detail = f"{parts} = {_fmt_hours(he_raw)} jam"
        cap_detail = f"min({_fmt_hours(cap)}, {_fmt_hours(he_raw)}) = {_fmt_hours(he_capped)} jam"
    else:
        detail = "Tidak ada = 0 jam"
        cap_detail = f"min({_fmt_hours(cap)}, 0) = 0 jam"

    return {
        "roles": other_items,
        "he_lainnya_raw": he_raw,
        "he_lainnya_capped": he_capped,
        "is_capped": is_capped,
        "detail_text": detail,
        "cap_text": cap_detail,
    }


def calculate_gpk_equivalence(gpk_items: list[dict]) -> dict:
    """
    Handle Guru Pembimbing Khusus (GPK) per Permendikdasmen 11/2025 Pasal 15 ayat (2):
      - Separate from 12-hour Jabatan Khusus and 6-hour capped Jabatan Lainnya.
      - Requires Admin verification unless explicitly verified via posisi_detail='gpk_verified'.
    """
    if not gpk_items:
        return {
            "has_gpk": False,
            "roles": [],
            "he_gpk": 0.0,
            "needs_gpk_review": False,
            "detail_text": "",
        }

    verified = all(
        str(item.get("posisi_detail") or "").lower() == "gpk_verified"
        for item in gpk_items
    )
    he_gpk = float(gpk_items[0]["jam"]) if verified else 0.0
    needs_review = not verified
    label = ", ".join(item["jabatan"] for item in gpk_items)
    detail = (
        f"GPK ({label}) = {_fmt_hours(he_gpk)} jam"
        if verified
        else f"GPK ({label}) — Perlu verifikasi kelayakan Guru Pendidikan Khusus"
    )
    return {
        "has_gpk": True,
        "roles": gpk_items,
        "he_gpk": he_gpk,
        "needs_gpk_review": needs_review,
        "detail_text": detail,
    }


def calculate_total_equivalence(
    normalized_roles: list[str],
    ref_lookup: dict[str, dict],
    raw_tokens: Optional[list[str]] = None,
) -> dict:
    """
    Compute full categorized Jam Ekuivalen Tugas Tambahan for one teacher row.

    Formula:
        HE_total = HE_khusus + HE_guru_wali + min(6, HE_lainnya)
        (+ HE_gpk only when verified as eligible GPK)

    Args:
        normalized_roles : list of normalized role names from Step 3
        ref_lookup       : {norm_space(nama_jabatan): {"nama_jabatan": str, "jam_ekuivalen": float, "kategori_jabatan": str|None, "posisi_detail": str|None}}
        raw_tokens       : optional original split tokens aligned with normalized_roles (used for rombel detection)
    """
    placeholder_keys = {"", "tidak ada jabatan tambahan", "tidak ada jabatan", "tidak ada", "-"}
    clean_roles = [r.strip() for r in normalized_roles if r and _norm_text(r) not in placeholder_keys]

    if not clean_roles:
        return {
            "is_no_jabatan": True,
            "role_count": 0,
            "he_khusus": 0.0,
            "he_guru_wali": 0.0,
            "he_lainnya_raw": 0.0,
            "he_lainnya_capped": 0.0,
            "he_gpk": 0.0,
            "he_total": 0.0,
            "has_guru_wali": False,
            "is_capped": False,
            "has_missing_ref": False,
            "has_unclassified": False,
            "has_multiple_special": False,
            "has_gpk_review": False,
            "missing_refs": [],
            "unclassified_roles": [],
            "jabatan_khusus_list": [],
            "guru_wali_list": [],
            "jabatan_lainnya_list": [],
            "gpk_list": [],
            "formula_breakdown": "0 (tidak ada jabatan tambahan)",
            "detail_text": "Tidak ada jabatan tambahan = 0 jam",
            "components": [],
        }

    special_items: list[dict] = []
    guru_wali_items: list[dict] = []
    other_items: list[dict] = []
    gpk_items: list[dict] = []
    components: list[dict] = []
    missing_refs: list[str] = []
    unclassified_roles: list[str] = []

    raw_list = raw_tokens or []

    seen_posisi_keys: set[str] = set()

    for idx, jab in enumerate(clean_roles):
        key = _norm_text(jab)
        ref = ref_lookup.get(key)
        if not ref:
            missing_refs.append(jab)
            components.append({
                "jabatan": jab,
                "jam": None,
                "kategori": None,
                "found": False,
                "classified": False,
            })
            continue

        posisi_detail = ref.get("posisi_detail")
        display_name = (
            str(posisi_detail).strip()
            if posisi_detail and str(posisi_detail).strip() and str(posisi_detail).strip().lower() != "gpk_verified"
            else ref["nama_jabatan"]
        )

        cat = ref.get("kategori_jabatan")
        if not cat or cat not in ROLE_CATEGORIES:
            unclassified_roles.append(display_name)
            components.append({
                "jabatan": display_name,
                "jam": float(ref["jam_ekuivalen"]),
                "kategori": None,
                "found": True,
                "classified": False,
            })
            continue

        # Deduplicate by Posisi Detail per teacher so identical normalized roles are counted once
        posisi_key = f"{cat}::{_norm_text(display_name)}"
        if posisi_key in seen_posisi_keys:
            continue
        seen_posisi_keys.add(posisi_key)

        base_jam = float(ref["jam_ekuivalen"])
        raw_hint = raw_list[idx] if idx < len(raw_list) else jab

        # For Koordinator Pembelajaran Berbasis Projek, multiply by rombel count (1..3)
        rombel = 1
        effective_jam = base_jam
        if cat == "jabatan_lainnya" and _is_per_rombel_role(ref["nama_jabatan"], posisi_detail):
            rombel, _ = _ekstrak_rombel(raw_hint)
            if rombel > 1:
                effective_jam = base_jam * rombel

        item = {
            "jabatan": display_name,
            "raw_jabatan": ref["nama_jabatan"],
            "jam": effective_jam,
            "jam_dasar": base_jam,
            "rombel": rombel,
            "kategori": cat,
            "posisi_detail": posisi_detail,
        }
        components.append({
            "jabatan": display_name,
            "raw_jabatan": ref["nama_jabatan"],
            "jam": effective_jam,
            "kategori": cat,
            "found": True,
            "classified": True,
        })

        if cat == "jabatan_khusus":
            special_items.append(item)
        elif cat == "guru_wali":
            guru_wali_items.append(item)
        elif cat == "gpk_khusus":
            gpk_items.append(item)
        else:
            other_items.append(item)

    res_special = calculate_special_role_equivalence(special_items)
    res_gw      = calculate_guru_wali_equivalence(guru_wali_items)
    res_other   = calculate_other_role_equivalence(other_items, cap=OTHER_ROLES_MAX_HOURS)
    res_gpk     = calculate_gpk_equivalence(gpk_items)

    has_missing = len(missing_refs) > 0
    has_unclassified = len(unclassified_roles) > 0
    blocked = has_missing or has_unclassified

    he_khusus = res_special["he_khusus"]
    he_gw     = res_gw["he_guru_wali"]
    he_lain_raw = res_other["he_lainnya_raw"]
    he_lain_cap = res_other["he_lainnya_capped"]
    he_gpk      = res_gpk["he_gpk"]

    he_total = None if blocked else float(he_khusus + he_gw + he_lain_cap + he_gpk)

    if blocked:
        formula_str = f"{_fmt_hours(he_khusus)} + {_fmt_hours(he_gw)} + min(6, {_fmt_hours(he_lain_raw)}) = ?"
    elif res_gpk["has_gpk"] and he_gpk > 0:
        formula_str = (
            f"{_fmt_hours(he_khusus)} + {_fmt_hours(he_gw)} + min(6, {_fmt_hours(he_lain_raw)}) "
            f"+ {_fmt_hours(he_gpk)} (GPK) = {_fmt_hours(he_total)}"
        )
    else:
        formula_str = (
            f"{_fmt_hours(he_khusus)} + {_fmt_hours(he_gw)} + min(6, {_fmt_hours(he_lain_raw)}) "
            f"= {_fmt_hours(he_total)}"
        )

    lines = [
        f"Jabatan Khusus: {res_special['detail_text']}",
        f"Guru Wali: {res_gw['detail_text']}",
        f"Jabatan Tambahan Lainnya: {res_other['detail_text']}",
        f"Penerapan Batas Maksimal: {res_other['cap_text']}",
    ]
    if res_gpk["has_gpk"]:
        lines.append(f"GPK: {res_gpk['detail_text']}")
    if blocked:
        lines.append("Perhitungan Akhir: Menunggu klasifikasi kategori / referensi jabatan")
    else:
        lines.append(
            f"Perhitungan Akhir: {_fmt_hours(he_khusus)} + {_fmt_hours(he_gw)} + {_fmt_hours(he_lain_cap)}"
            + (f" + {_fmt_hours(he_gpk)}" if he_gpk > 0 else "")
            + f" = {_fmt_hours(he_total)} jam/minggu"
        )

    return {
        "is_no_jabatan": False,
        "role_count": len(clean_roles),
        "he_khusus": he_khusus,
        "he_guru_wali": he_gw,
        "he_lainnya_raw": he_lain_raw,
        "he_lainnya_capped": he_lain_cap,
        "he_gpk": he_gpk,
        "he_total": he_total,
        "has_guru_wali": res_gw["has_guru_wali"],
        "is_capped": res_other["is_capped"],
        "has_missing_ref": has_missing,
        "has_unclassified": has_unclassified,
        "has_multiple_special": res_special["has_multiple_special"],
        "has_gpk_review": res_gpk["needs_gpk_review"],
        "missing_refs": missing_refs,
        "unclassified_roles": unclassified_roles,
        "jabatan_khusus_list": [x["jabatan"] for x in res_special["roles"]],
        "guru_wali_list": [x["jabatan"] for x in res_gw["roles"]],
        "jabatan_lainnya_list": [f"{x['jabatan']} ({_fmt_hours(x['jam'])})" for x in res_other["roles"]],
        "gpk_list": [x["jabatan"] for x in res_gpk["roles"]],
        "formula_breakdown": formula_str,
        "detail_text": "\n".join(lines),
        "components": components,
    }
