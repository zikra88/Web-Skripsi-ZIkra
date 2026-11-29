# LAPORAN REVISI PERHITUNGAN JAM EKUIVALEN TUGAS TAMBAHAN GURU

**Proyek:** Teacher Workload Clustering  
**Tanggal:** 29 November 2026  
**Versi Rumus:** `v2_separated_cap6`  
**Rumus Resmi:** `HE_total = HE_khusus + HE_guru_wali + min(6, HE_lainnya)`  

---

## 1. Penyebab Kesalahan Perhitungan Sebelumnya

Pada implementasi awal tahap Preprocessing Step 4 (`run_equivalence` di `backend/app/services/preprocessing.py`), perhitungan **Jam Ekuivalen Tugas Tambahan** dilakukan dengan **penjumlahan datar (flat sum)** terhadap seluruh jabatan tambahan yang dimiliki seorang guru:

- Tidak ada pemisahan antara **Jabatan Khusus** (12 jam/minggu), **Guru Wali** (2 jam/minggu), dan **Jabatan Tambahan Lainnya**.
- Tidak ada pembatasan maksimal **6 jam/minggu** pada akumulasi **Jabatan Tambahan Lainnya**.
- Akibatnya, guru yang memegang lebih dari 3 jabatan tambahan lainnya (misalnya Wali Kelas + Pembina OSIS + Pembina Ekskul + Guru Piket = 7 jam) menerima nilai akumulasi melebihi batas maksimal 6 jam yang ditetapkan dalam regulasi (Permendikdasmen No. 11 Tahun 2025 & Kepmendikdasmen No. 221/P/2025).
- Selain itu, **Guru Wali** dan **Wali Kelas** berisiko tercampur jika tidak dipisahkan secara eksplisit pada level kategori dan normalisasi.

---

## 2. Rumus Baru yang Diterapkan

Perhitungan Jam Ekuivalen Tugas Tambahan kini menggunakan rumus terkategorisasi:

$$\text{HE}_{\text{total}} = \text{HE}_{\text{khusus}} + \text{HE}_{\text{guru\_wali}} + \min(6, \text{HE}_{\text{lainnya}})$$

Keterangan komponen:
- **`HE_khusus`**: Total jam ekuivalen dari jabatan kategori **Jabatan Khusus** (12 jam/minggu, tanpa batas 6 jam; varian jabatan yang sama seperti *Wakil Kepala Sekolah* dan *Waka Kurikulum* pada satu guru dideduplikasi agar tidak dihitung ganda).
- **`HE_guru_wali`**: Jam ekuivalen **Guru Wali** (2 jam/minggu, terpisah dari Wali Kelas, dan **tidak** terkena batas maksimal 6 jam).
- **`HE_lainnya`**: Akumulasi jam ekuivalen seluruh **Jabatan Tambahan Lainnya**, lalu dibatasi maksimal **6 jam/minggu** (`min(6, HE_lainnya)`).
- **`HE_gpk`** (opsional khusus): Jam ekuivalen **Guru Pembimbing Khusus (GPK)** (6 jam/minggu) hanya ditambahkan apabila referensi GPK telah diverifikasi kelayakannya oleh Admin (`posisi_detail = 'gpk_verified'`).

---

## 3. Daftar Kategori Jabatan & Aturan Klasifikasi

Sistem mengelompokkan referensi jabatan (`role_references.kategori_jabatan`) ke dalam empat kategori resmi:

| Kode Kategori | Label UI | Nilai Standar | Aturan Batas 6 Jam | Contoh Jabatan |
|---|---|---|---|---|
| `jabatan_khusus` | Jabatan Khusus | 12 jam/minggu | Tidak terkena cap 6 jam | Wakil Kepala Satuan Pendidikan (Waka/Wakasek), Ketua Program Keahlian (Kaprog/Kaprodi), Kepala Perpustakaan (Kapus), Kepala Laboratorium (Kalab), Kepala Bengkel (Kabeng), Kepala Unit Produksi / Teaching Factory (TEFA) |
| `guru_wali` | Guru Wali | 2 jam/minggu | Tidak terkena cap 6 jam | Guru Wali, Gr. Wali (dipisahkan ketat dari Wali Kelas) |
| `jabatan_lainnya` | Jabatan Tambahan Lainnya | Sesuai referensi | **Dibatasi maks. 6 jam** (`min(6, sum)`) | Wali Kelas, Pembina OSIS, Pembina Ekstrakurikuler, Guru Piket, Koordinator P5/PBP/Projek (dengan dukungan perkalian rombel 1–3), PKG, PKB, TPPK, BKK, LSP-P1, KKG/MGMP |
| `gpk_khusus` | Guru Pembimbing Khusus (GPK) | 6 jam/minggu | Terpisah dari Jabatan Khusus & Lainnya | Guru Pembimbing Khusus / GPK (memerlukan verifikasi Admin) |

Jabatan yang bersifat ambigu (seperti `"Kepala Sekolah"`, `"Pemb"`, `"Wakil"`, `"Prasarana"`) secara sengaja dibiarkan `null` (belum diklasifikasikan) agar ditinjau secara manual oleh Admin.

---

## 4. Penanganan Khusus Guru Pembimbing Khusus (GPK)

Sesuai Permendikdasmen No. 11 Tahun 2025 Pasal 15 ayat (2):
- GPK **tidak** dimasukkan ke dalam kategori `jabatan_khusus` (12 jam) maupun `jabatan_lainnya` (cap 6 jam).
- GPK ditempatkan di kategori khusus `gpk_khusus`.
- Secara default, baris guru dengan GPK diberi flag `has_gpk_review = True` dan kontribusi `he_gpk = 0` sampai Admin menandai referensi tersebut sebagai terverifikasi (`posisi_detail = 'gpk_verified'`) melalui halaman **Data Konversi Jabatan Tambahan**.

---

## 5. Perubahan Skema Database & Migrasi

File diubah:
- `backend/app/models/__init__.py`
- `backend/app/core/database.py`

Kolom baru yang ditambahkan via migrasi aman (`_run_safe_migrations()`):
1. Tabel `role_references`:
   - `kategori_jabatan` (`VARCHAR(50)`, nullable)
   - `posisi_detail` (`VARCHAR(100)`, nullable)
2. Tabel `analyses`:
   - `equivalence_formula_version` (`VARCHAR(50)`, nullable)
   - `equivalence_formula_text` (`VARCHAR(255)`, nullable)
3. Tabel `clustering_runs`:
   - `preprocessing_formula_version` (`VARCHAR(50)`, nullable)

Hasil backfill otomatis (`_backfill_role_categories()`) pada 315 referensi jabatan aktif di database:
- `jabatan_lainnya`: 252
- `jabatan_khusus`: 58
- `guru_wali`: 2
- `None` (Perlu Tinjau Admin): 3 (`Pemb`, `Wakil`, `Prasarana`)

---

## 6. Perubahan Backend

1. **Service Baru — `backend/app/services/equivalence_calculator.py`:**
   - Konstanta `ROLE_CATEGORIES`, `CATEGORY_LABELS`, `EQUIVALENCE_FORMULA_VERSION = "v2_separated_cap6"`, `EQUIVALENCE_FORMULA_TEXT`, `OTHER_ROLES_MAX_HOURS = 6.0`.
   - `classify_role_reference_category()` dengan ekspansi singkatan aman (`\bgr(?:\.\s*|\b\s+)`, `\b(?:ka|kep)(?:\.\s*|\b\s+)`, dll.) sehingga tidak salah mencocokkan substring di dalam kata utuh.
   - `special_role_group_key()` untuk deduplikasi varian Jabatan Khusus pada guru yang sama.
   - Fungsi modular: `calculate_special_role_equivalence()`, `calculate_guru_wali_equivalence()`, `calculate_other_role_equivalence()`, `calculate_gpk_equivalence()`, dan `calculate_total_equivalence()`.
2. **Preprocessing — `backend/app/services/preprocessing.py`:**
   - Step 3 (`normalize_roles`): Penambahan entri eksplisit `"guru wali" -> "Guru Wali"` dan `"gr.wali" -> "Guru Wali"` (terpisah dari Wali Kelas), serta pola regex untuk Kaprog, Kabeng, TEFA, dan GPK.
   - Step 4 (`run_equivalence`): Menggunakan `calculate_total_equivalence()`, menghasilkan kolom output terstruktur (`Jabatan Khusus`, `he_khusus`, `Guru Wali`, `he_guru_wali`, `Jabatan Tambahan Lainnya`, `he_lainnya_raw`, `he_lainnya_capped`, `he_gpk`, `Jam Ekuivalen Tugas Tambahan`, `jam_ekuivalen_rumus`, `jam_ekuivalen_detail`), memblokir Step 5 apabila masih ada referensi yang belum diklasifikasikan, menyimpan snapshot perbandingan rumus lama vs baru (`equivalence_comparison.json`), dan mencatat versi rumus pada `Analysis`.
3. **Schemas & API Role References — `backend/app/schemas/role_references.py`, `backend/app/api/role_references.py`:**
   - Menambahkan `kategori_jabatan` dan `posisi_detail` pada endpoint CRUD, filter query `?kategori=`, template Excel, serta `import-preview` / `import-confirm`.

---

## 7. Perubahan Frontend

1. **`frontend/src/pages/RoleReferencePage.jsx`:**
   - Menambahkan kolom **Kategori** dengan badge warna per kategori serta tag `Terverifikasi` untuk GPK terverifikasi.
   - Menambahkan dropdown filter kategori (termasuk filter **Perlu Tinjau** dengan jumlah jabatan belum terklasifikasi) dan banner peringatan apabila ada jabatan aktif yang belum diklasifikasikan.
   - Memperbarui `RoleFormModal` dengan dropdown pilihan **Kategori Jabatan** dan checkbox **Verifikasi Kelayakan GPK** saat kategori `gpk_khusus` dipilih.
2. **`frontend/src/pages/PreprocessingPage.jsx` (Tab Step 4 — Perhitungan Jam Ekuivalen):**
   - Menambahkan banner rumus resmi (`v2_separated_cap6`).
   - Menambahkan kartu statistik kategori: **Memiliki Jab. Khusus**, **Memiliki Guru Wali**, **Terkena Batas 6 Jam**, selain statistik Min/Mean/Max dan kelengkapan referensi.
   - Menambahkan peringatan terstruktur untuk: referensi hilang, jabatan belum diklasifikasikan, guru dengan >1 Jabatan Khusus berbeda, dan GPK belum terverifikasi.
   - Menambahkan bagian **Perbandingan Hasil Rumus Lama vs Rumus Baru** (rata-rata lama vs baru, selisih, serta daftar contoh baris yang berubah).
   - Menambahkan tabel rincian per kategori (Jabatan Khusus, Guru Wali, Jabatan Lainnya Raw → Cap 6, Total HE, Rumus) beserta modal **Lihat Detail** per guru.

---

## 8. Hasil Pengujian Unit & Integrasi

Seluruh pengujian dijalankan setelah perubahan backend dan frontend selesai:

1. **Unit Test Rumus Baru (`test_equivalence_formula.py`) — 11/11 PASSED:**
   - Contoh 1: Waka (12) + Guru Wali (2) + [Walas(2) + Ekskul(2) + Piket(1) = 5] → **19 jam** (`is_capped=False`).
   - Contoh 2: 0 + Guru Wali (2) + [Walas(2) + OSIS(2) + Ekskul(2) + Piket(1) = min(6, 7) = 6] → **8 jam** (`is_capped=True`).
   - Contoh 3: Kalab (12) + 0 + [KoordPK(2) + Ekskul(2) + Walas(2) + Piket(1) + OSIS(2) = min(6, 9) = 6] → **18 jam** (`is_capped=True`).
   - Contoh 4: Kaprog (12) + Guru Wali (2) + min(6, 0) → **14 jam**.
   - Pemisahan klasifikasi `Guru Wali` vs `Wali Kelas` terverifikasi.
   - Deduplikasi varian Jabatan Khusus yang sama (Waka + Waka Kurikulum → 12 jam).
   - Multi Jabatan Khusus berbeda terdeteksi (`has_multiple_special=True`).
   - GPK belum terverifikasi diberi flag review (0 jam) dan GPK terverifikasi memberi 6 jam.
   - Jabatan belum terklasifikasi memblokir perhitungan final (`he_total=None`).
2. **Regresi Normalisasi Cell 6 (`test_clean_jam.py`) — PASSED.**
3. **Regresi Pipeline Preprocessing Lengkap (`test_prompt3.py`) — 27/27 PASSED.**
4. **Regresi K-Means Clustering (`test_prompt4.py`) — 22/22 PASSED.**
5. **Regresi Evaluasi Silhouette Score (`test_prompt5.py`) — 25/25 PASSED.**

---

## 9. Perbandingan Hasil Rumus Lama vs Baru pada Dataset Aktual

Simulasi read-only dijalankan terhadap dataset preprocessing historis (`Analysis #1 — Analisis DATA Beban Guru`, 1.088 baris setelah pembersihan):
- Guru dengan **Jabatan Khusus**: **158 guru**
- Guru dengan **Guru Wali**: **484 guru**
- Guru dengan **Jabatan Lainnya terkena batas 6 jam**: **12 guru**
- Dari 1.072 baris yang memiliki pasangan nilai valid: **12 baris** mengalami perubahan nilai akibat penerapan batas maksimal 6 jam pada Jabatan Tambahan Lainnya.
- Rata-rata Jam Ekuivalen berubah dari **4.8769 jam** (rumus lama) menjadi **4.8591 jam** (rumus baru).

---

## 10. Dampak Downstream & Preservasi Histori

- Tahapan **Outlier (Step 5)**, **Transformasi Square Root (Step 6)**, **Standardisasi Z-Score (Step 7)**, **K-Means Clustering (Prompt 4)**, dan **Evaluasi Silhouette Score (Prompt 5)** tidak diubah algoritmanya.
- Hasil analisis dan clustering run sebelumnya tetap dipertahankan utuh sebagai histori di database tanpa dijalankan ulang otomatis.
- Apabila Admin ingin menghasilkan clustering baru dengan rumus ekuivalen yang telah diperbaiki, Admin cukup menjalankan ulang Step 4 (atau membuat Analisis baru) lalu menjalankan Step 5–7, K-Means Clustering, dan Evaluasi Silhouette.

---

## 11. Data yang Memerlukan Peninjauan Admin

1. **3 Referensi Jabatan Aktif Belum Terklasifikasikan:** `Pemb`, `Wakil`, `Prasarana`. Admin dapat meninjau atau menonaktifkan entri fragmen tersebut di halaman **Data Konversi Jabatan Tambahan** (filter *Perlu Tinjau*).
2. **Verifikasi GPK:** Jika dataset mengandung jabatan GPK, Admin perlu mencentang opsi *Verifikasi Kelayakan GPK* pada modal edit referensi apabila guru memenuhi syarat Permendikdasmen 11/2025 Pasal 15 ayat (2).
3. **Multi Jabatan Khusus:** Guru dengan >1 Jabatan Khusus berbeda akan ditandai otomatis di Step 4 untuk ditinjau Admin.

---

## 12. Verifikasi Build Frontend

Build produksi frontend (`npm run build` dengan Vite 6.4.6) selesai tanpa error:
- `2078 modules transformed`
- Output: `dist/index.html`, `dist/assets/index-BHkQ5_G3.css` (34.25 kB), `dist/assets/index-BJEJQyvx.js` (966.41 kB).

---

## 13. Kesimpulan

Revisi perhitungan **Jam Ekuivalen Tugas Tambahan** menggunakan rumus resmi `HE_total = HE_khusus + HE_guru_wali + min(6, HE_lainnya)` telah diimplementasikan secara menyeluruh pada database, backend service, API, frontend UI, serta terverifikasi melalui 11 unit test rumus baru dan seluruh suite regresi (Prompt 3, 4, dan 5).
