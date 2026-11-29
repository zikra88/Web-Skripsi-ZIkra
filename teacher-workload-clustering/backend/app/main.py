"""
FastAPI application entry point.
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError as PydanticValidationError

from app.core.config import settings, BASE_DIR
from app.core.database import init_db
from app.core.security import hash_password
from app.api import auth, users, datasets, role_references, analyses, dashboard, preprocessing, clustering, evaluation


# ─────────────────── Admin bootstrap ───────────────────────────

def _create_initial_admin():
    """
    Create the first admin account if none exists.
    Runs once on startup; never overwrites existing data.
    """
    from app.core.database import SessionLocal
    from app.models import User, RoleEnum

    db = SessionLocal()
    try:
        admin_exists = (
            db.query(User).filter(User.role == RoleEnum.admin).first()
        )
        if admin_exists:
            return  # Admin already created — skip

        admin = User(
            username=settings.ADMIN_USERNAME,
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            role=RoleEnum.admin,
            is_active=True,
        )
        db.add(admin)
        db.commit()
        print(
            f"[STARTUP] Admin account created: username='{settings.ADMIN_USERNAME}'"
        )
    except Exception as exc:
        db.rollback()
        print(f"[STARTUP] Failed to create admin: {exc}")
    finally:
        db.close()


# ─────────────────── Lifespan ──────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_db()
    _create_initial_admin()
    # Ensure upload/export/processed directories exist
    settings.upload_path
    settings.export_path
    (BASE_DIR / "processed").mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "results").mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "evaluations").mkdir(parents=True, exist_ok=True)
    yield
    # Shutdown (nothing needed)


# ─────────────────── App factory ──────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    description="Teacher Workload Clustering — REST API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(datasets.router, prefix="/api")
app.include_router(role_references.router, prefix="/api")
app.include_router(analyses.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(preprocessing.router, prefix="/api")
app.include_router(clustering.router, prefix="/api")
app.include_router(evaluation.router, prefix="/api")


# ─────────────────── Exception handlers ───────────────────────

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "error": {
                "code": exc.status_code,
                "message": exc.detail,
            },
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # exc.errors() may contain non-serializable Python objects in 'ctx';
    # strip them to only keep JSON-safe fields.
    safe_errors = []
    for err in exc.errors():
        safe_errors.append({
            "type": err.get("type"),
            "loc": list(err.get("loc", [])),
            "msg": err.get("msg"),
            "input": str(err.get("input", "")),
        })
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Validation error",
            "error": {
                "code": 422,
                "message": "Validation error",
                "fields": safe_errors,
            },
        },
    )


@app.exception_handler(PydanticValidationError)
async def pydantic_validation_exception_handler(request: Request, exc: PydanticValidationError):
    safe_errors = []
    for err in exc.errors():
        safe_errors.append({
            "type": err.get("type"),
            "loc": list(err.get("loc", [])),
            "msg": err.get("msg"),
            "input": str(err.get("input", "")),
        })
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Validation error",
            "error": {
                "code": 422,
                "message": "Validation error",
                "fields": safe_errors,
            },
        },
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "error": {
                "code": 500,
                "message": "Internal server error",
            },
        },
    )


# ─────────────────── Health check ─────────────────────────────

@app.get("/api/health", tags=["health"])
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "env": settings.APP_ENV,
        "version": "0.1.0",
    }


@app.get("/api/health/db", tags=["health"])
def db_health_check():
    from app.core.database import engine
    from sqlalchemy import text

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": str(exc)},
        )
