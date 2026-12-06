"""Application entry point: creates the FastAPI app, middleware, and error handlers."""

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.database import Base, engine
from app.logging_config import setup_logging
from app.routers import analysis, auth

setup_logging()
logger = logging.getLogger("opportunityshield")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once at startup: create the tables if they don't exist yet.
    Base.metadata.create_all(bind=engine)
    logger.info("OpportunityShield started")
    yield
    logger.info("OpportunityShield stopped")


app = FastAPI(
    title="OpportunityShield",
    description=(
        "Paste an email or job/internship offer and get a **rule-based risk assessment**.\n\n"
        "This tool highlights warning signs. It can NOT guarantee that an opportunity is "
        "genuine or fake, so always verify independently."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


# ---------- Middleware: runs around every request ----------
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s -> %s (%.1f ms)", request.method, request.url.path, response.status_code, duration_ms
    )
    response.headers["X-Process-Time-ms"] = f"{duration_ms:.1f}"
    return response


# ---------- Exception handlers ----------
@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    logger.exception("Database error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=503, content={"detail": "Database is temporarily unavailable. Try again later."}
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    # Log the full traceback for us, but show the user nothing sensitive.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# ---------- Routes ----------
app.include_router(auth.router)
app.include_router(analysis.router)


@app.get("/", tags=["Health"])
def root():
    return {"app": "OpportunityShield", "status": "running", "docs": "/docs"}


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok"}
