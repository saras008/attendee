import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging_config import configure_logging, request_id_ctx
from app.core.metrics import metrics
from app.core.rate_limit import close_rate_limit_pool
from app.jobs.apply_cleaning_standards import run_periodically
from app.phase6 import report_files
from app.services import apk_security, device_notices
from app.core.versioning import API_VERSION, API_VERSION_HEADER, DEPRECATED_ROUTES
from app.schemas.errors import ValidationErrorResponse

configure_logging()
logger = logging.getLogger("smart_attendance")

settings = get_settings()


@asynccontextmanager
async def lifespan(application: FastAPI):
    from app.core.database import get_db
    from app.attendance.services import policy_notices
    task = asyncio.create_task(run_periodically())
    retention = None if get_db in application.dependency_overrides else asyncio.create_task(apk_security.purge())
    notices = (asyncio.create_task(device_notices.run())
               if settings.device_notifications_enabled and get_db not in application.dependency_overrides else None)
    policies = None if get_db in application.dependency_overrides else asyncio.create_task(policy_notices.run_periodically())
    exports = None if get_db in application.dependency_overrides else asyncio.create_task(report_files.run_periodically())
    try:
        yield
    finally:
        if policies:
            policies.cancel()
            with suppress(asyncio.CancelledError):
                await policies
        if retention:
            retention.cancel()
            with suppress(asyncio.CancelledError):
                await retention
        if notices:
            notices.cancel()
            with suppress(asyncio.CancelledError):
                await notices
        if exports:
            exports.cancel()
        task.cancel()
        with suppress(asyncio.CancelledError):
            if exports:
                await exports
        with suppress(asyncio.CancelledError):
            await task
        await close_rate_limit_pool()


app = FastAPI(
    title=settings.app_name,
    version=API_VERSION,
    description="Enterprise Smart Attendance API foundation",
    lifespan=lifespan,
    responses={422: {"model": ValidationErrorResponse, "description": "Request validation failed."}},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)

@app.middleware("http")
async def request_context(request: Request, call_next):
    incoming = request.headers.get("x-request-id", "").strip()
    request_id = incoming[:64] or uuid.uuid4().hex
    request.state.request_id = request_id
    token = request_id_ctx.set(request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
        duration = time.perf_counter() - started
        route = request.scope.get("route")
        route_path = getattr(route, "path", None) or "unmatched"
        metrics.record_request(
            method=request.method,
            route=route_path,
            status=response.status_code,
            duration_seconds=duration,
        )
        logger.info(
            "request completed",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round(duration * 1000, 2),
                }
            },
        )
        response.headers["X-Request-ID"] = request_id
        response.headers[API_VERSION_HEADER] = API_VERSION
        for prefix, sunset in DEPRECATED_ROUTES.items():
            if request.url.path.startswith(prefix):
                response.headers["Deprecation"] = "true"
                response.headers["Sunset"] = sunset
                break
        return response
    finally:
        request_id_ctx.reset(token)


app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.exception_handler(RequestValidationError)
async def safe_validation_handler(request: Request, exc: RequestValidationError):
    errors = [
        {"loc": list(error.get("loc", [])), "msg": error.get("msg", "invalid value")}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Validation error",
            "code": "validation_error",
            "errors": errors,
        },
    )


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": getattr(exc, "code", "bad_request")},
    )


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": str(exc.detail), "code": "http_error"},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(Exception)
async def safe_unhandled_handler(request: Request, exc: Exception):
    logger.exception(
        "Unhandled error on %s %s",
        request.method,
        request.url.path,
        extra={"extra_fields": {"request_id": getattr(request.state, "request_id", "")}},
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error", "code": "internal_error"})


@app.get("/health/live", tags=["Health"])
async def liveness():
    return {"status": "alive"}


@app.get("/health/metrics", tags=["Health"])
async def request_metrics():
    return metrics.snapshot()


@app.get("/health/ready", tags=["Health"])
async def readiness():
    from sqlalchemy import text
    from app.core.database import engine
    from app.core.config import get_settings
    from redis.asyncio import Redis

    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))

    from app.core.rate_limit import get_rate_limit_pool

    redis = Redis(connection_pool=get_rate_limit_pool())
    try:
        await redis.ping()
    finally:
        await redis.aclose()

    return {"status": "ready"}
