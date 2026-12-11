"""FastAPI application entry point for Medicine-Check backend_v2."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_db_path
from app.database import init_database
from app.routes import admin, alternatives, assistant, auth_user, detection, health, medicines, prescription, user_profile


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_database(get_db_path())
    yield


app = FastAPI(
    title="Medicine-Check API v2",
    version="2.0.0",
    description="Modular FastAPI backend backed by the unified 252,795-record SQLite medicine database.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def standardized_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, "error": str(exc.detail)})


@app.exception_handler(RequestValidationError)
async def standardized_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "Validation error", "errors": exc.errors()})


app.include_router(health.router)
app.include_router(auth_user.router)
app.include_router(user_profile.router)
app.include_router(alternatives.router)
app.include_router(medicines.router)
app.include_router(detection.router)
app.include_router(prescription.router)
app.include_router(assistant.router)
app.include_router(admin.router)
