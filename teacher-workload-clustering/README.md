# Analisis Pengelompokan Beban Kerja Guru
## K-Means Clustering · Teacher Workload Analysis

> Aplikasi web full-stack untuk penelitian analisis pengelompokan beban kerja guru
> berdasarkan jam mengajar/minggu dan jam ekuivalen tugas tambahan menggunakan metode K-Means Clustering.

---

## Teknologi yang Digunakan

| Layer     | Teknologi |
|-----------|-----------|
| Frontend  | React 18, Vite, Tailwind CSS, React Router v6, Recharts, TanStack Table, Lucide React, Axios |
| Backend   | Python, FastAPI, SQLAlchemy, Pydantic v2, Uvicorn |
| Database  | SQLite (via SQLAlchemy) |
| ML/Data   | Scikit-learn, Pandas, NumPy |
| Auth      | Session cookie (HttpOnly, itsdangerous), bcrypt |

---

## Struktur Folder

```
teacher-workload-clustering/
├── frontend/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/     # Komponen UI reusable (ui.jsx, Sidebar.jsx)
│   │   ├── layouts/        # AppLayout, Guards (RequireAuth, RequireAdmin)
│   │   ├── pages/          # Halaman (LoginPage, DashboardPage, dll.)
│   │   ├── services/       # API client (axios) dan service layer
│   │   ├── hooks/          # Custom hooks (useAuth)
│   │   └── utils/
│   ├── public/
│   ├── package.json
│   ├── vite.config.js
│   ├── tailwind.config.js
│   └── index.html
├── backend/
│   ├── app/
│   │   ├── api/            # Router endpoints (auth, users, datasets, dll.)
│   │   ├── core/           # Config, database, security
│   │   ├── models/         # SQLAlchemy ORM models
│   │   ├── schemas/        # Pydantic schemas
│   │   ├── services/       # Business logic (diisi di prompt berikutnya)
│   │   ├── utils/
│   │   └── main.py         # FastAPI app entry point
│   ├── uploads/            # File Excel yang diunggah
│   ├── exports/            # File hasil ekspor
│   ├── requirements.txt
│   └── .env.example
├── database/
│   └── database.db         # SQLite database (auto-created)
└── README.md
```

---

## Instalasi dan Menjalankan Aplikasi

### Prasyarat

- **Node.js** ≥ 18.x dan npm ≥ 9.x
- **Python** ≥ 3.11

---

### 1. Clone / Siapkan Proyek

```bash
cd teacher-workload-clustering
```

---

### 2. Konfigurasi Environment Variables Backend

```bash
# Salin file contoh
cp backend/.env.example backend/.env
```

Edit `backend/.env` sesuai kebutuhan:

```env
# Application
APP_NAME="Teacher Workload Clustering"
APP_ENV=development
DEBUG=true

# Database (path relatif dari folder backend/)
DATABASE_URL=sqlite:///../database/database.db

# Session Security — WAJIB diubah di production!
SECRET_KEY=your-very-secret-key-change-this-in-production-min-32-chars
SESSION_MAX_AGE=28800

# Admin Account (auto-created on first run)
ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123

# CORS
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

# File Storage
UPLOAD_DIR=uploads
EXPORT_DIR=exports
MAX_UPLOAD_SIZE_MB=50
```

> ⚠️ Jangan commit file `.env` ke version control. File ini sudah ada di `.gitignore`.

---

### 3. Instalasi Backend (Python)

```bash
cd backend

# Buat virtual environment
python -m venv venv

# Aktifkan virtual environment
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

---

### 4. Menjalankan Backend

```bash
# Pastikan virtual environment aktif
# Dari folder backend/
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend tersedia di: `http://localhost:8000`
- API Docs (Swagger): `http://localhost:8000/api/docs`
- Health check: `http://localhost:8000/api/health`
- DB health check: `http://localhost:8000/api/health/db`

---

### 5. Instalasi Frontend

```bash
cd frontend
npm install
```

---

### 6. Menjalankan Frontend

```bash
# Dari folder frontend/
npm run dev
```

Frontend tersedia di: `http://localhost:5173`

---

## Pembuatan Akun Admin Awal

Ketika backend pertama kali dijalankan, sistem akan **otomatis memeriksa** apakah sudah ada akun Admin:

- **Jika belum ada** → akun Admin dibuat menggunakan `ADMIN_USERNAME` dan `ADMIN_PASSWORD` dari file `.env`
- **Jika sudah ada** → tidak ada akun baru yang dibuat, data lama tidak ditimpa

```
[STARTUP] Admin account created: username='admin'
```

Pesan ini hanya muncul sekali pada jalankan pertama.

> 🔐 Segera ubah password Admin setelah login pertama (fitur manajemen akun tersedia di tahap berikutnya).

---

## Autentikasi dan Pembatasan Akses

| Role    | Hak Akses |
|---------|-----------|
| Admin   | Akses penuh ke semua fitur |
| Pengguna| Dashboard, Hasil Clustering, Evaluasi |

**Halaman yang hanya bisa diakses Admin:**
- Upload Data Guru
- Konversi Jabatan
- Preprocessing
- Manajemen Akun

Pembatasan akses diterapkan di **backend** (HTTP 403) dan juga menyembunyikan menu di **frontend**.

Session berlaku **8 jam** (dapat diubah via `SESSION_MAX_AGE` di `.env`).

---

## Tabel Database

| Tabel | Deskripsi |
|-------|-----------|
| `users` | Data pengguna (admin & user) |
| `datasets` | Riwayat file Excel yang diunggah |
| `analyses` | Riwayat analisis K-Means |
| `role_references` | Mapping jabatan ↔ jam ekuivalen |
| `user_analysis_access` | Kontrol akses pengguna ke analisis tertentu |

---

## API Endpoints

| Prefix | Deskripsi |
|--------|-----------|
| `GET /api/health` | Health check |
| `GET /api/health/db` | Database connection check |
| `POST /api/auth/login` | Login |
| `POST /api/auth/logout` | Logout |
| `GET /api/auth/me` | Cek session aktif |
| `GET/POST /api/users` | Manajemen pengguna (Admin) |
| `GET/POST /api/datasets` | Dataset management |
| `POST /api/datasets/upload` | Upload file Excel (Admin) |
| `GET/POST /api/role-references` | Referensi jabatan |
| `GET/POST /api/analyses` | Manajemen analisis |

Dokumentasi lengkap: `http://localhost:8000/api/docs`

---

## Pengembangan Bertahap

Proyek ini dikembangkan secara bertahap:

- **Prompt 0** ✅ — Fondasi (struktur, auth, database, design system)
- **Prompt 1** — Upload Data Guru & manajemen dataset
- **Prompt 2** — Konversi Jabatan & referensi jabatan
- **Prompt 3** — Preprocessing data
- **Prompt 4** — K-Means Clustering
- **Prompt 5** — Evaluasi & Silhouette Score
- **Prompt 6** — Manajemen Akun
- **Prompt 7** — Dashboard lengkap

---

## Catatan Penting

- Jangan hapus folder `backend/uploads/` — berisi file sumber dataset
- Jangan hapus folder `database/database.db` — berisi seluruh data aplikasi
- Setiap analisis baru **tidak menimpa** analisis lama (riwayat tersimpan)
- File Excel yang diunggah disimpan dengan nama internal unik (UUID) untuk menghindari konflik
