from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from app.config import get_settings
from app.database import Base, engine, SessionLocal
from app.models.medicine import Medicine
from app.routes import medicines, detection, assistant, admin, prescription
from app.knowledge_base.importers.json_importer import import_from_json_file

settings = get_settings()


def _seed_initial_data():
    seed_path = Path(__file__).resolve().parent / "knowledge_base" / "sources" / "indian_medicines_seed.json"
    if not seed_path.exists():
        return
    db = SessionLocal()
    try:
        if db.query(Medicine).count() == 0:
            import_from_json_file(
                db=db,
                file_path=seed_path,
                source_name="Initial Indian Medicine Seed (CDSCO/Manufacturer PI)",
                created_by="system",
            )
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _seed_initial_data()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Assisted Fake Drug Detection & Medicine Information Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(medicines.router)
app.include_router(detection.router)
app.include_router(assistant.router)
app.include_router(admin.router)
app.include_router(prescription.router)


@app.get("/", tags=["Health"])
def root():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/health", tags=["Health"])
@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
    }


@app.get("/health/ready", tags=["Health"])
def readiness_check():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return {
            "status": "ready",
            "database": "connected",
            "app": settings.APP_NAME,
        }
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable")
    finally:
        db.close()
