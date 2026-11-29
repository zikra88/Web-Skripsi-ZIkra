"""
Database connection and session management using SQLAlchemy.
"""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from sqlalchemy.pool import StaticPool
from pathlib import Path

from app.core.config import settings


# Ensure database directory exists
db_path = Path(settings.DATABASE_URL.replace("sqlite:///", ""))
db_path.parent.mkdir(parents=True, exist_ok=True)

# Create SQLAlchemy engine
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
    echo=settings.DEBUG,
)


# Enable WAL mode and foreign keys on SQLite
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency — yields a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _run_safe_migrations():
    """Add new columns safely to existing SQLite tables without touching historical data."""
    from sqlalchemy import text
    migrations = [
        ("role_references", "kategori_jabatan", "VARCHAR(50)"),
        ("role_references", "posisi_detail", "VARCHAR(100)"),
        ("analyses", "equivalence_formula_version", "VARCHAR(50)"),
        ("analyses", "equivalence_formula_text", "VARCHAR(255)"),
        ("clustering_runs", "preprocessing_formula_version", "VARCHAR(50)"),
    ]
    with engine.begin() as conn:
        for table, col_name, col_type in migrations:
            rows = conn.execute(text(f'PRAGMA table_info("{table}")')).fetchall()
            existing_cols = {r[1] for r in rows}
            if col_name not in existing_cols:
                conn.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{col_name}" {col_type}'))


def _backfill_role_categories():
    """Conservatively classify existing RoleReference rows that have kategori_jabatan=NULL."""
    from app.models import RoleReference
    from app.services.equivalence_calculator import classify_role_reference_category

    db = SessionLocal()
    try:
        unclassified = db.query(RoleReference).filter(RoleReference.kategori_jabatan.is_(None)).all()
        updated = 0
        for ref in unclassified:
            cat = classify_role_reference_category(ref.nama_jabatan, ref.jam_ekuivalen)
            if cat:
                ref.kategori_jabatan = cat
                updated += 1
        if updated:
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def init_db():
    """Create all tables defined in models and apply safe additive migrations."""
    # Import all models so SQLAlchemy registers them before create_all
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _run_safe_migrations()
    _backfill_role_categories()
