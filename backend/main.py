"""Nestmate API entry point."""
import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.core.config import settings
from app.core.database import SessionLocal, init_db
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import setup_logging
from app.routers import admin, auth, discovery, flats, listings, matches, payments, premium, profiles, providers, tiffin, trust, verification
from app.services import demo_service, scheduler, storage_service

setup_logging()
logger = logging.getLogger("nestmate")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # Runs in the background so the server starts accepting requests straight away.
    seeding = asyncio.create_task(asyncio.to_thread(demo_service.seed_if_possible)) if settings.DEMO_MODE else None
    task = asyncio.create_task(scheduler.scheduler_loop()) if settings.SCHEDULER_ENABLED else None
    logger.info("%s v%s started (%s)", settings.APP_NAME, settings.APP_VERSION, settings.ENVIRONMENT)
    yield
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.APP_NAME, version=settings.APP_VERSION, lifespan=lifespan,
    description="Backend for Nestmate: flatmate matching with an optional shared tiffin service.",
    docs_url="/docs", redoc_url="/redoc", openapi_url="/openapi.json",
)

app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["X-Request-ID"])
register_exception_handlers(app)


@app.middleware("http")
async def request_logging(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info("%s %s -> %s (%.0f ms) [%s]", request.method, request.url.path, response.status_code, (time.perf_counter() - started) * 1000, request_id)
    return response


for module in (auth, verification, profiles, discovery, matches, listings, flats, tiffin, providers, payments, premium, trust, admin):
    app.include_router(module.router, prefix=settings.API_PREFIX)

app.mount(settings.MEDIA_URL_PATH, StaticFiles(directory=str(storage_service.PUBLIC_DIR)), name="media")


@app.get("/health", tags=["Health"])
def health():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        logger.exception("Health check database failure")
        database = "error"
    finally:
        db.close()
    return {"status": "ok" if database == "ok" else "degraded", "database": database, "version": settings.APP_VERSION}