# REPORT PROMPT 2 — Upload Data Guru & Data Konversi Jabatan Tambahan

**Tanggal:** 29 November 2026  
**Status:** ✅ SELESAI — 38/38 tes lulus

---

## 1. Fitur yang Dibangun

### 1.1 Halaman Upload Data Guru (`/upload`)
- Area drag-and-drop untuk upload file Excel (`.xlsx` / `.xls`)
- Selector worksheet jika file memiliki lebih dari satu sheet
- Ringkasan validasi: kolom wajib ditemukan, kolom hilang, jumlah baris/kolom, warning
- Badge kolom: wajib (hijau) dan opsional (abu-abu)
- Preview isi dataset dalam modal tabel scrollable
- Daftar riwayat upload dengan tanggal, ukuran, jumlah baris/kolom, sheet
- Tombol hapus dataset (dengan konfirmasi; tidak bisa hapus jika sudah ada analisis terkait)
- Loading indicator saat upload berlangsung
- Notifikasi sukses/gagal
- **Hanya Admin** yang dapat mengakses halaman ini

### 1.2 Halaman Data Konversi Jabatan Tambahan (`/role-reference`)
- Tabel daftar jabatan tambahan dengan kolom: Nama Jabatan, Jam Ekuivalen, Keterangan, Status
- Tambah jabatan baru via modal form
- Edit jabatan existing via modal form
- Soft-delete (nonaktifkan) jabatan — data tetap tersimpan di DB sebagai `is_active=False`
- Hard-delete via `?force=true` (hanya lewat API langsung; frontend gunakan soft-delete)
- Filter: tampilkan aktif saja / tampilkan semua termasuk nonaktif
- Pencarian berdasarkan nama jabatan
- Statistik: total aktif, total nonaktif, rata-rata jam ekuivalen
- Download template Excel kosong untuk referensi format import
- Import bulk dari Excel dengan 2 tahap:
  - **Preview** — validasi dan deteksi konflik tanpa menulis ke DB
  - **Confirm** — commit data valid ke DB; bisa pilih lewati atau timpa konflik
- **Hanya Admin** yang dapat menulis; pengguna biasa dapat membaca (GET)

---

## 2. API Endpoint yang Ditambahkan / Dimodifikasi

### Dataset Endpoints (`/api/datasets`)

| Method | Path | Deskripsi | Akses |
|--------|------|-----------|-------|
| `POST` | `/datasets/validate` | Validasi file Excel, simpan sementara, kembalikan info sheet & kolom | Admin |
| `POST` | `/datasets/validate-sheet` | Re-validasi sheet berbeda pada file sementara yang sama | Admin |
| `POST` | `/datasets/save` | Simpan dataset secara permanen ke DB dan disk | Admin |
| `GET` | `/datasets/` | Daftar semua dataset beserta jumlah analisis | Admin |
| `GET` | `/datasets/{id}` | Detail satu dataset | Admin |
| `GET` | `/datasets/{id}/preview` | Semua baris dataset sebagai JSON | Admin |
| `DELETE` | `/datasets/{id}` | Hapus dataset (gagal jika ada analisis terkait) | Admin |

### Role Reference Endpoints (`/api/role-references`)

| Method | Path | Deskripsi | Akses |
|--------|------|-----------|-------|
| `GET` | `/role-references/` | Daftar jabatan (aktif; `?include_inactive=true` untuk semua) | Auth |
| `GET` | `/role-references/template` | Download template Excel kosong | Admin |
| `POST` | `/role-references/import-preview` | Preview import dari Excel (tidak menulis ke DB) | Admin |
| `POST` | `/role-references/import-confirm` | Commit import ke DB | Admin |
| `POST` | `/role-references/` | Tambah satu jabatan | Admin |
| `GET` | `/role-references/{id}` | Detail satu jabatan | Auth |
| `PATCH` | `/role-references/{id}` | Update jabatan | Admin |
| `DELETE` | `/role-references/{id}` | Soft-delete (`?force=true` untuk hard-delete) | Admin |

---

## 3. Perubahan Database

Tidak ada perubahan skema tabel — menggunakan tabel `datasets` dan `role_references` yang sudah didefinisikan pada Prompt 0.

**Field penting yang digunakan:**
- `Dataset.notes` — menyimpan JSON `{"sheet_name": "..."}` diikuti catatan opsional (dipisah `|`)
- `Dataset.filename_internal` — nama file UUID di disk (`backend/uploads/`)
- `Dataset.file_path` — path absolut ke file di disk
- `RoleReference.is_active` — soft-delete flag

---

## 4. Penyimpanan File

- File Excel diunggah disimpan di: `backend/uploads/`
- Format nama file permanen: `{uuid_hex}.{ext}` (contoh: `342b25bb0722417f8c3729a37c0d7d40.xlsx`)
- File sementara selama validasi: `tmp_{uuid_hex}.{ext}` — dihapus/diubah nama setelah `save` dipanggil
- File biner **tidak** disimpan di SQLite — hanya path-nya
- Riwayat upload **tidak** ditimpa; setiap upload menghasilkan record baru

---

## 5. Dependensi Baru

Ditambahkan ke `requirements.txt`:
```
xlrd==2.0.1    # Membaca file .xls (Excel lama)
xlwt==1.3.0    # Menulis file .xls (opsional, untuk kompatibilitas)
```

Sudah terinstal di virtualenv melalui `pip install` sebelum laporan ini ditulis.

---

## 6. Bug yang Ditemukan dan Diperbaiki

| # | Bug | Root Cause | Perbaikan |
|---|-----|-----------|-----------|
| 1 | `encode_multipart()` crash saat `files={}` | `body` tidak diinisialisasi sebelum `body +=` di baris akhir | Rewrite fungsi dengan `body = b""` sebagai inisialisasi awal |
| 2 | `GET /datasets/{id}/preview` → 500 | `df.to_dict()` menghasilkan `numpy.float64(nan)` yang tidak JSON-serializable | Gunakan `df.to_json(orient="records")` + `json.loads()` sebagai pipeline serialisasi |
| 3 | `POST /role-references/` dengan `jam_ekuivalen < 0` → 500 | Handler `RequestValidationError` memanggil `exc.errors()` yang mengembalikan dict berisi objek Python `ValueError` (tidak serializable) | Strip field `ctx` dari error list; hanya kirim `type`, `loc`, `msg`, `input` sebagai string |
| 4 | Role reference leftover dari run sebelumnya menyebabkan `import-confirm` menganggap semua row sebagai "update" (bukan "insert") | Cleanup hanya melakukan soft-delete; ref tetap ada di DB sebagai `is_active=False` | Test script menjalankan pre-cleanup hard-delete (`?force=true`) di awal, dan hard-delete semua ref di cleanup akhir |
| 5 | `Create test user → 201` gagal di run kedua | User `user_p2` masih ada di DB dari run sebelumnya yang gagal cleanup | Test script menghapus user lama sebelum membuat ulang di awal setiap run |

---

## 7. Hasil Tes

```
Test suite: test_prompt2.py (port 8003)
Total: 38 tes
Lulus: 38 ✓
Gagal: 0 ✗

Rincian:
  ✓ Admin login → 200
  ✓ Create test user → 201
  ✓ User login → 200
  ✓ POST /datasets/validate → 200
  ✓ Dataset is_valid=True
  ✓ tmp_filename returned
  ✓ row_count correct (2)
  ✓ Non-Excel rejected → 422
  ✓ User POST /datasets/validate → 403
  ✓ POST /datasets/save → 201
  ✓ Dataset ID returned
  ✓ GET /datasets/ admin → 200
  ✓ At least 1 dataset in list
  ✓ GET /datasets/ user → 403
  ✓ GET /datasets/{id}/preview → 200
  ✓ Preview has 2 rows
  ✓ Second upload → 201
  ✓ Second upload has different ID
  ✓ POST /role-references/import-preview → 200
  ✓ 2 valid rows detected
  ✓ 2 invalid rows detected
  ✓ POST /role-references/import-confirm → 200
  ✓ 2 rows inserted
  ✓ GET /role-references/ → 200
  ✓ At least 2 refs in list
  ✓ POST /role-references/ → 201
  ✓ Duplicate → 409
  ✓ PATCH /role-references/{id} → 200
  ✓ jam_ekuivalen updated to 5.0
  ✓ User POST /role-references/ → 403
  ✓ User GET /role-references/ → 200
  ✓ DELETE /role-references/{id} → 204
  ✓ Soft-deleted ref still accessible
  ✓ is_active=False after soft delete
  ✓ GET /role-references/template → 200
  ✓ Template is Excel
  ✓ Negative jam_ekuivalen → 422
  ✓ Cleanup done
```

---

## 8. Item yang Belum Dikerjakan (Untuk Prompt Berikutnya)

| Halaman | Status | Catatan |
|---------|--------|---------|
| Preprocessing | Placeholder | Akan dibangun di Prompt 3 |
| K-Means Clustering | Belum dimulai | Akan dibangun di Prompt 3+ |
| Evaluasi (Silhouette Score) | Belum dimulai | Akan dibangun di Prompt 3+ |

---

## 9. File yang Dibuat / Dimodifikasi

### Backend
| File | Aksi |
|------|------|
| `backend/app/api/datasets.py` | Dibuat ulang — full CRUD + validate + preview |
| `backend/app/api/role_references.py` | Dibuat ulang — full CRUD + bulk import + template |
| `backend/app/schemas/datasets.py` | Diperbarui — `DatasetDetailResponse`, `DatasetListResponse` |
| `backend/app/schemas/role_references.py` | Diperbarui — `RoleReferenceImportPreview`, validator |
| `backend/app/main.py` | Diperbarui — fix `RequestValidationError` handler (JSON-safe errors) |
| `backend/requirements.txt` | Diperbarui — tambah `xlrd==2.0.1`, `xlwt==1.3.0` |

### Frontend
| File | Aksi |
|------|------|
| `frontend/src/pages/UploadPage.jsx` | Dibuat — halaman upload dengan drag-drop, preview, history |
| `frontend/src/pages/RoleReferencePage.jsx` | Dibuat — CRUD + import + template download |
| `frontend/src/services/datasetService.js` | Dibuat — service layer untuk dataset API |
| `frontend/src/services/roleRefService.js` | Dibuat — service layer untuk role-reference API |
| `frontend/src/App.jsx` | Diperbarui — route `/upload` dan `/role-reference` |
