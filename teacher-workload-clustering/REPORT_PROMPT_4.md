# REPORT PROMPT 4 — Implementasi K-Means Clustering dan Hasil Pengelompokan

**Tanggal:** 29 November 2026  
**Status:** ✅ SELESAI — 22/22 tes lulus (Prompt 4), 30/30 (regresi Prompt 1), 38/38 (regresi Prompt 2), 27/27 (regresi Prompt 3), Frontend build OK

---

## 1. Fitur yang Dibangun

### 1.1 Konfigurasi Algoritma K-Means (Tetap Sesuai Penelitian)
- **Jumlah Cluster (K):** `3` (tetap, tanpa opsi pengubahan K maupun metode Elbow).
- **Label Cluster:** `C1` (label internal `0`), `C2` (label internal `1`), `C3` (label internal `2`) — tidak diganti dengan kategori tingkat beban kerja (rendah/sedang/tinggi), disertai catatan bahwa nomor cluster merupakan identitas hasil algoritma.
- **Inisialisasi:** `k-means++`
- **Random State Base:** `42`
- **Jumlah Percobaan (`n_init`):** `10` percobaan eksplisit menggunakan seed deterministik dari `np.random.RandomState(42)` (`n_init=1` per percobaan untuk melacak masing-masing nilai inertia, iterasi, dan konvergensi).
- **Maksimum Iterasi:** `300`
- **Toleransi:** `0.0001`
- **Fitur Input:** `z_jam_mengajar` dan `z_jam_ekuivalen` dari dataset final hasil preprocessing (`backend/processed/{analysis_id}/final.csv`).

### 1.2 Pelacakan Iterasi Centroid & Penyimpanan Non-Overwrite
- Setiap eksekusi clustering membuat entitas `ClusteringRun` baru dan menyimpan seluruh artefak pada direktori terpisah `backend/results/{run_id}/` (`cluster_results.csv`, `centroid_history.json`, `trials.json`, `summary.json`), sehingga hasil clustering sebelumnya tidak pernah tertimpa.
- Pergerakan centroid per iterasi dilacak mulai dari iterasi `0` (centroid awal `kmeans_plusplus`) hingga konvergen menggunakan aturan toleransi `sklearn` dan diverifikasi kesesuaiannya terhadap `best_km.cluster_centers_` (`atol=1e-4`).

### 1.3 Antarmuka Halaman Hasil Clustering (`/clustering`)
Menggantikan placeholder sebelumnya dengan halaman **Hasil Clustering** 6-tab:
1. **Pemilih Analisis & Riwayat Run:** Menampilkan analisis preprocessing berstatus selesai beserta info dataset, tanggal preprocessing, jumlah data akhir, ketersediaan kolom Z-Score, dan riwayat eksekusi clustering. Tombol **Jalankan Clustering** hanya muncul untuk Admin.
2. **Tab 1 — Ringkasan:** 4 kartu metrik (`Total Guru`, `Jumlah Cluster (K)`, `Inertia Terbaik`, `Jumlah Iterasi`), tabel konfigurasi model K-Means, catatan interpretasi label `C1`/`C2`/`C3`, serta kartu profil ringkas per cluster.
3. **Tab 2 — Visualisasi Cluster:** Scatter plot interaktif (Recharts `ScatterChart`) untuk seluruh data guru berwarna per cluster + marker segitiga Centroid + tooltip detail guru (nama, sekolah, cluster, Z-Score, jam aktual), serta Donut chart distribusi persentase anggota cluster.
4. **Tab 3 — Iterasi Centroid:** Grafik garis pergerakan koordinat centroid per iterasi dengan filter `Semua / C1 / C2 / C3` dan tabel riwayat koordinat mulai dari iterasi `0 (Init)`.
5. **Tab 4 — Perbandingan Inertia:** Kartu ringkasan (`Min`, `Max`, `Mean`, `Range`), grafik batang perbandingan 10 percobaan inisialisasi (menandai percobaan terbaik dengan warna primer dan bintang), serta tabel detail seed, inertia, iterasi, dan status konvergensi.
6. **Tab 5 — Statistik Cluster:** Tabel centroid (Z-Score + rata-rata aktual + jumlah anggota + persentase) serta kartu statistik detail (`Mean`, `Min`, `Max`) per cluster.
7. **Tab 6 — Tabel Hasil:** Menggunakan `@tanstack/react-table` dengan sticky header, pencarian guru/sekolah/jabatan, filter cluster & sekolah, sorting kolom, paginasi, dan modal detail saat baris diklik.

### 1.4 Export & Kontrol Akses
- **Export Excel (`.xlsx`):** 6 worksheet (`Ringkasan`, `Distribusi Cluster`, `Centroid`, `Iterasi Centroid`, `Perbandingan Inertia`, `Tabel Hasil`).
- **Export PDF (`.pdf`):** Generator PDF 1.4 native menghasilkan laporan terstruktur berisi ringkasan konfigurasi, distribusi cluster, posisi centroid akhir, dan perbandingan 10 percobaan inertia.
- **Kontrol Akses:**
  - Hanya **Admin** yang dapat menjalankan clustering (`POST /api/clustering/analyses/{id}/run`) serta mengelola akses pengguna melalui modal **Kelola Akses** (`GET/POST/DELETE /api/clustering/analyses/{id}/access`).
  - **User biasa** hanya dapat melihat dan mengekspor clustering run untuk analisis yang telah diberikan akses melalui `user_analysis_access`.

---

## 2. Model Database & API Endpoint

### Tabel Database Baru (`backend/app/models/__init__.py`)
- `clustering_runs` (`ClusteringRun`): menyimpan konfigurasi K-Means, parameter percobaan terbaik (`best_trial`, `best_seed`, `best_inertia`, `n_iterations`, `converged`, `total_data`), status eksekusi, dan `result_path`.
- `clustering_trials` (`ClusteringTrial`): menyimpan detail 10 percobaan inisialisasi (`trial_number`, `seed`, `inertia`, `n_iterations`, `converged`, `is_best`).
- `cluster_centroids` (`ClusterCentroid`): menyimpan centroid final skala Z-Score, rata-rata nilai aktual, dan jumlah anggota untuk `C1`, `C2`, `C3`.

### Clustering Endpoints (`/api/clustering`)

| Method | Path | Akses | Deskripsi |
|--------|------|-------|-----------|
| `GET` | `/clustering/available-analyses` | Auth | Daftar analisis preprocessing berstatus `completed` |
| `POST` | `/clustering/analyses/{id}/run` | Admin | Jalankan K-Means Clustering (`K=3`, 10 trials) di background |
| `GET` | `/clustering/runs` | Auth | Riwayat run clustering (terfilter akses untuk user biasa) |
| `GET` | `/clustering/runs/{run_id}` | Auth+Access | Detail & status satu clustering run |
| `DELETE` | `/clustering/runs/{run_id}` | Admin | Hapus clustering run beserta direktori hasilnya |
| `GET` | `/clustering/runs/{run_id}/summary` | Auth+Access | Ringkasan statistik, konfigurasi, centroid, profil cluster |
| `GET` | `/clustering/runs/{run_id}/clusters` | Auth+Access | Distribusi jumlah dan persentase anggota C1/C2/C3 |
| `GET` | `/clustering/runs/{run_id}/centroids` | Auth+Access | Daftar centroid akhir dari tabel `cluster_centroids` |
| `GET` | `/clustering/runs/{run_id}/iterations` | Auth+Access | Riwayat pergerakan centroid tiap iterasi (mulai iterasi 0) |
| `GET` | `/clustering/runs/{run_id}/inertia-trials` | Auth+Access | Hasil 10 percobaan inertia & penanda percobaan terbaik |
| `GET` | `/clustering/runs/{run_id}/results` | Auth+Access | Tabel hasil guru terpaginasi dengan search, filter, dan sorting |
| `GET` | `/clustering/runs/{run_id}/schools` | Auth+Access | Daftar sekolah unik untuk dropdown filter |
| `GET` | `/clustering/runs/{run_id}/export/excel` | Auth+Access | Unduh workbook Excel 6-sheet |
| `GET` | `/clustering/runs/{run_id}/export/pdf` | Auth+Access | Unduh laporan PDF |
| `GET` | `/clustering/analyses/{id}/access` | Admin | Daftar pengguna yang memiliki akses ke analisis |
| `POST` | `/clustering/analyses/{id}/access` | Admin | Beri akses analisis kepada pengguna |
| `DELETE` | `/clustering/analyses/{id}/access/{user_id}` | Admin | Cabut akses analisis pengguna |

---

## 3. File yang Dibuat / Dimodifikasi

### Backend
- `backend/app/models/__init__.py` — Penambahan `ClusteringStatusEnum`, `ClusteringRun`, `ClusteringTrial`, `ClusterCentroid`
- `backend/app/schemas/clustering.py` — Skema Pydantic untuk run, trial, centroid, available analysis, dan akses
- `backend/app/services/clustering.py` — Eksekusi 10 trials K-Means, pelacakan & verifikasi iterasi centroid, komputasi statistik cluster, paginasi hasil, serta builder export Excel 6-sheet dan PDF 1.4
- `backend/app/api/clustering.py` — Router REST API `/api/clustering` beserta kontrol akses
- `backend/app/api/preprocessing.py` — Pembersihan `ClusteringRun` terkait saat analisis dihapus (`DELETE /preprocessing/analyses/{id}`)
- `backend/app/main.py` — Registrasi router `clustering` dan pembuatan direktori `results/` saat startup

### Frontend
- `frontend/src/services/clusteringService.js` — Client Axios untuk seluruh endpoint clustering, export, dan manajemen akses
- `frontend/src/pages/ClusteringPage.jsx` — Antarmuka lengkap pemilihan analisis, 6-tab hasil clustering, visualisasi Recharts, TanStack Table, modal detail guru, dan modal kelola akses
- `frontend/src/App.jsx` — Menghubungkan rute `/clustering` ke `ClusteringPage`

---

## 4. Verifikasi & Pengujian

| Pengujian | Hasil | Catatan |
|-----------|-------|---------|
| `test_prompt4.py` (port `8005`) | **22/22 PASS** | Fixed config (`K=3`, `k-means++`, `n_init=10`, `max_iter=300`, `tol=0.0001`, `random_state=42`), 10 trials, centroid history parity, search/filter/schools, Excel 6-sheet, PDF `%PDF-1.4`, grant/revoke access, multi-run non-overwrite |
| Regresi `test_prompt1.py` (port `8002`) | **30/30 PASS** | Login, Dashboard, dan Manajemen Pengguna tetap berfungsi normal |
| Regresi `test_prompt2.py` (port `8003`) | **38/38 PASS** | Upload Excel dan Konversi Jabatan Tambahan tetap berfungsi normal |
| Regresi `test_prompt3.py` (port `8004`) | **27/27 PASS** | Pipeline Preprocessing 7 tahap, alias, dan export tetap berfungsi normal |
| `npm run build` (`vite build`) | **EXIT 0** | Production bundle Vite berhasil dibuat (`2076 modules transformed`) |
