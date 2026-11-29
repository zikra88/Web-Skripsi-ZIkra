# REPORT PROMPT 3 — Preprocessing Data Guru

**Tanggal:** 29 November 2026  
**Status:** ✅ SELESAI — 27/27 tes lulus (Prompt 3), 30/30 (regresi Prompt 1), 38/38 (regresi Prompt 2), Frontend build OK

---

## 1. Fitur yang Dibangun

### 1.1 Pemilihan Dataset & Manajemen Analisis Preprocessing (`/preprocessing`)
- Daftar dataset hasil upload (nama file, worksheet, tanggal upload, jumlah baris/kolom, pengunggah).
- Riwayat analisis preprocessing yang pernah dibuat beserta statusnya (`pending`, `running`, `completed`, `failed`), dapat dibuka kembali kapan saja.
- Pembuatan analisis baru terhubung ke tabel `analyses` dengan nama analisis dan catatan opsional.
- **Hanya Admin** yang dapat mengakses halaman dan seluruh endpoint preprocessing (`require_admin`).

### 1.2 Pipeline Preprocessing 7 Tahap Berurutan (Horizontal Stepper / Tabs)
1. **Validasi Data (`validate`)**: Memeriksa kolom wajib (`Nama Guru SMA`, `Nama Sekolah SMA`, `Jumlah Jam Mengajar/Minggu`, `Jabatan Tambahan`), tipe data, serta jumlah sel kosong per kolom.
2. **Pembersihan Data (`clean`)**: Menghapus duplikat identik, memvalidasi format angka `Jumlah Jam Mengajar/Minggu` (mengecualikan baris tidak valid/negatif beserta alasan), mendeteksi potensi duplikat `(Nama Guru, Nama Sekolah)`, dan konfirmasi pengisian jabatan tambahan kosong menjadi `"Tidak Ada Jabatan Tambahan"`.
3. **Normalisasi Jabatan (`normalize`)**: Memecah jabatan majemuk (separator `+`, `,`, `;`, `/`, baris baru, `dan`), memetakan variasi penulisan dengan kamus default (`DEFAULT_ALIAS_MAP`) + tabel `role_aliases`, serta menampilkan token yang belum terpetakan untuk langsung dipetakan oleh Admin.
4. **Perhitungan Jam Ekuivalensi (`equivalence`)**: Menghitung `Jam Ekuivalen Tugas Tambahan` berdasarkan `role_references` aktif (snapshot disimpan ke `ref_snapshot.json`), mendukung multi-jabatan dan `Tidak Ada Jabatan Tambahan` (= 0), serta menampilkan peringatan dan tautan ke halaman `/role-reference` jika ada referensi jabatan yang hilang.
5. **Identifikasi Outlier IQR (`outlier`)**: Menghitung Q1, Median, Q3, IQR, Lower Bound, dan Upper Bound (`np.percentile`) untuk kedua variabel serta menandai outlier (`is_outlier`, `is_outlier_jam`, `is_outlier_ekuivalen`) tanpa menghapus atau mengubah data asli. Dilengkapi grafik perbandingan kuartil (Recharts `BarChart`).
6. **Transformasi Square Root (`transform`)**: Memvalidasi tidak adanya nilai negatif sebelum menerapkan `np.sqrt` (`sqrt_jam_mengajar`, `sqrt_jam_ekuivalen`), menampilkan statistik perbandingan Min/Max/Mean/Std dan 4 histogram distribusi sebelum vs sesudah transformasi (Recharts `BarChart`).
7. **Standardisasi Z-Score & Dataset Final (`standardize`)**: Menstandarisasi variabel dengan `sklearn.preprocessing.StandardScaler` (`z_jam_mengajar`, `z_jam_ekuivalen`), menyimpan parameter scaler (`scaler_params.json`), menulis `final.csv`, menampilkan scatter plot Z-Score (Recharts `ScatterChart`), serta menyediakan ekspor **Excel Multi-Sheet** (`.xlsx`, termasuk `Audit_Preprocessing`) dan **CSV Final** (`.csv`).

### 1.3 Ketahanan & Konsistensi Pipeline
- **Invalidasi Berantai**: Menjalankan ulang suatu tahap otomatis menandai seluruh tahap berikutnya menjadi `pending` dan membersihkan output tahap hilir.
- **Penyimpanan per Analisis**: Seluruh file hasil tiap tahap disimpan terpisah pada `backend/processed/{analysis_id}/` tanpa mengubah file Excel mentah.

---

## 2. Model Database & API Endpoint

### Tabel Database Baru (`backend/app/models/__init__.py`)
- `analysis_preprocessing_steps` (`AnalysisPreprocessingStep`): status, `summary_json`, `result_file`, `rows_in`, `rows_out`, `error_message`, `started_at`, `completed_at`.
- `role_aliases` (`RoleAlias`): `alias` (unik), `canonical`, `is_active`, `created_by`.

### Preprocessing Endpoints (`/api/preprocessing`)
Semua endpoint menggunakan autentikasi session cookie (`HttpOnly`) dan wajib role `admin` (`403` untuk user biasa).

| Method | Path | Deskripsi |
|--------|------|-----------|
| `GET` | `/preprocessing/datasets` | Daftar dataset terunggah untuk pemilihan analisis |
| `POST` | `/preprocessing/analyses` | Buat entitas analisis preprocessing baru |
| `GET` | `/preprocessing/analyses` | Daftar seluruh analisis |
| `GET` | `/preprocessing/analyses/{id}` | Detail analisis beserta status seluruh tahap |
| `DELETE` | `/preprocessing/analyses/{id}` | Hapus analisis dan direktori `processed/{id}/` |
| `GET` | `/preprocessing/analyses/{id}/steps` | Daftar status 7 tahap preprocessing |
| `POST` | `/preprocessing/analyses/{id}/validate` | Jalankan Tahap 1 — Validasi Data |
| `POST` | `/preprocessing/analyses/{id}/clean` | Jalankan Tahap 2 — Pembersihan Data |
| `POST` | `/preprocessing/analyses/{id}/normalize` | Jalankan Tahap 3 — Normalisasi Jabatan |
| `POST` | `/preprocessing/analyses/{id}/equivalence` | Jalankan Tahap 4 — Perhitungan Ekuivalensi |
| `POST` | `/preprocessing/analyses/{id}/outliers` | Jalankan Tahap 5 — Identifikasi Outlier IQR |
| `POST` | `/preprocessing/analyses/{id}/transform` | Jalankan Tahap 6 — Transformasi Square Root |
| `POST` | `/preprocessing/analyses/{id}/standardize` | Jalankan Tahap 7 — Standardisasi Z-Score |
| `GET` | `/preprocessing/analyses/{id}/step-data/{step}` | Preview baris hasil CSV suatu tahap (paginasi/limit) |
| `GET` | `/preprocessing/analyses/{id}/final-data` | Data final beserta `scatter_data` & ringkasan akhir |
| `GET` | `/preprocessing/analyses/{id}/export` | Unduh Excel multi-sheet + `Audit_Preprocessing` |
| `GET` | `/preprocessing/analyses/{id}/export-csv` | Unduh dataset final CSV (`final.csv`) |
| `GET` | `/preprocessing/role-aliases` | Daftar kamus alias jabatan kustom |
| `POST` | `/preprocessing/role-aliases` | Tambah/perbarui alias jabatan |
| `DELETE` | `/preprocessing/role-aliases/{id}` | Nonaktifkan alias jabatan (`is_active=False`) |

---

## 3. File yang Dibuat / Dimodifikasi

### Backend
- `backend/app/models/__init__.py` — Model `AnalysisPreprocessingStep`, `RoleAlias`, enum `PreprocessingStepEnum`, `StepStatusEnum`
- `backend/app/schemas/preprocessing.py` — Skema Pydantic request/response preprocessing
- `backend/app/services/preprocessing.py` — Logika eksekusi 7 tahap, preview, JSON sanitization (`_safe_json`), dan builder export Excel
- `backend/app/api/preprocessing.py` — Router REST API `/api/preprocessing`
- `backend/app/main.py` — Registrasi router `preprocessing` dan pembuatan direktori `processed/` saat startup

### Frontend
- `frontend/src/services/preprocessingService.js` — Client API Axios untuk seluruh endpoint preprocessing & unduhan file
- `frontend/src/pages/PreprocessingPage.jsx` — Antarmuka 7-tab interaktif dengan visualisasi Recharts, tabel preview, manajemen alias, dan export
- `frontend/src/App.jsx` — Menghubungkan rute `/preprocessing` ke `PreprocessingPage`

---

## 4. Hasil Verifikasi & Pengujian

- **Backend Import Check**: `from app.main import app; from app.services.preprocessing import run_validate` — OK (`55` routes terdaftar)
- **Frontend Production Build** (`npm run build`): Vite build selesai tanpa error (`✓ built in 5.70s`)
- **Test Suite Prompt 3** (`test_prompt3.py`, port `8004`): **27/27 passed**
  - Validasi 7 tahap berurutan dari dataset Excel `.xlsx` hingga `final.csv` (`z_jam_mengajar`, `z_jam_ekuivalen`)
  - Penanganan jabatan kosong, duplikat, jam tidak valid, unmapped alias + tambah alias baru, multi-jabatan, outlier IQR tanpa penghapusan, sqrt histogram, Z-score mean ≈ 0
  - Ekspor Excel multi-sheet (7 sheet termasuk `Audit_Preprocessing`) dan CSV final
  - Kontrol akses admin-only (`403` untuk user biasa pada GET/POST preprocessing & export)
  - Invalidasi berantai saat Tahap 2 dijalankan ulang (`normalize`..`standardize` kembali `pending`)
- **Regresi Prompt 1** (`test_prompt1.py`, port `8002`): **30/30 passed**
- **Regresi Prompt 2** (`test_prompt2.py`, port `8003`): **38/38 passed**
