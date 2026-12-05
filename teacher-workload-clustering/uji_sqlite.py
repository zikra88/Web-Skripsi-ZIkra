import sqlite3
from pathlib import Path

# Sesuaikan dengan lokasi database proyek
db_path = Path(__file__).resolve().parent / "database" / "database.db"

if not db_path.is_file():
    raise FileNotFoundError("File database tidak ditemukan!")

# Membuka database dalam mode read-only
db_uri = f"file:{db_path.resolve().as_posix()}?mode=ro"

with sqlite3.connect(db_uri, uri=True) as conn:
    cursor = conn.cursor()

    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        ORDER BY name
    """)

    tables = cursor.fetchall()

    print("Koneksi SQLite berhasil!")
    print("\nDaftar tabel:")

    for (table_name,) in tables:
        print("-", table_name)

print("\nPengujian database selesai.")