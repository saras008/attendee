import asyncio
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.backups import database_api, receipts, vault
from app.core import cluster_maintenance, maintenance
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging_config import configure_logging, request_id_ctx
from app.core.metrics import metrics
from app.core.rate_limit import close_rate_limit_pool
from app.core.versioning import API_VERSION, API_VERSION_HEADER, DEPRECATED_ROUTES
from app.jobs.apply_cleaning_standards import run_periodically
from app.phase6 import report_files
from app.schemas.errors import ValidationErrorResponse
from app.services import apk_security, device_notices

configure_logging()
logger = logging.getLogger("smart_attendance")

settings = get_settings()
production = settings.app_env.strip().lower() in {"prod", "production"}
if production and settings.app_process not in {"api", "dashboard_staging"}:
    raise RuntimeError("Refusing to serve the API under a non-API database identity")


@asynccontextmanager
async def lifespan(application: FastAPI):
    from app.attendance.services import policy_notices
    from app.core.database import get_db
    from app.services import employment_review, placement_service
    if settings.cluster_node == "secondary":
        try:
            yield
        finally:
            await close_rate_limit_pool()
        return
    publisher = (asyncio.create_task(cluster_maintenance.publish(settings))
                 if settings.cluster_node == "primary" else None)
    task = asyncio.create_task(run_periodically())
    retention = None if get_db in application.dependency_overrides else asyncio.create_task(apk_security.purge())
    notices = (asyncio.create_task(device_notices.run())
               if settings.device_notifications_enabled and get_db not in application.dependency_overrides else None)
    placements = None if get_db in application.dependency_overrides else asyncio.create_task(placement_service.run_periodically())
    employment = None if get_db in application.dependency_overrides else asyncio.create_task(employment_review.run_periodically())
    dedicated = os.getenv("SEPARATE_QUEUE_WORKERS") == "1"
    policies = None if dedicated or get_db in application.dependency_overrides else asyncio.create_task(policy_notices.run_periodically())
    exports = None if dedicated or get_db in application.dependency_overrides else asyncio.create_task(report_files.run_periodically())
    try:
        yield
    finally:
        if publisher:
            publisher.cancel()
            with suppress(asyncio.CancelledError):
                await publisher
        if employment:
            employment.cancel()
            with suppress(asyncio.CancelledError):
                await employment
        if placements:
            placements.cancel()
            with suppress(asyncio.CancelledError):
                await placements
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
    openapi_url=None if production else "/openapi.json",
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

def receipt_unavailable():
    return JSONResponse(status_code=503, content={
        "detail": "Penerimaan belum terkonfirmasi. Ulangi dengan ID dan isi yang sama.",
        "code": "receipt_pending",
    }, headers={"Retry-After": "5", "Cache-Control": "no-store"})


@app.middleware("http")
async def request_context(request: Request, call_next):
    if not request.url.path.startswith("/health/"):
        window = await cluster_maintenance.current(settings)
        state = (window["state"], window.get("mode"), window.get("modules"))
        if state != getattr(request.app.state, "maintenance_status", ("normal", None, None)):
            request.app.state.maintenance_status = state
            logger.info("maintenance transition", extra={"extra_fields": {"window": window}})
        if maintenance.blocks(window, request.method, request.url.path, settings.api_v1_prefix):
            metrics.record_request(method=request.method, route="maintenance", status=503, duration_seconds=0)
            headers = {"Retry-After": "15", "Cache-Control": "no-store"}
            if window["mode"] == "restore":
                headers["X-Database-Maintenance"] = "1"
            return JSONResponse(status_code=503, content={
                "detail": "Pemeliharaan sedang berlangsung. " + window["message"],
                "code": "maintenance", "retryable": True,
            }, headers=headers)
        if settings.cluster_node == "secondary":
            # The archive and monitor files belong to the primary volume.
            route = request.url.path.removeprefix(settings.api_v1_prefix).strip("/")
            if route in {"admin/system-health", "reports/governance"} or (
                route == "admin/database-backups" or route.startswith("admin/database-backups/")
            ):
                return JSONResponse(
                    {"detail": "Layanan operasional belum tersedia.", "code": "primary_required"},
                    status_code=503,
                    headers={"Cache-Control": "no-store", "Retry-After": "15"},
                )
    incoming = request.headers.get("x-request-id", "").strip()
    import re

    from app.services.audit_service import record_sensitive_request
    request_id = incoming if re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", incoming) and "authorization" not in request.headers else uuid.uuid4().hex
    request.state.request_id = request_id
    token = request_id_ctx.set(request_id)
    started = time.perf_counter()
    try:
        try:
            protected = receipts.protected(request.method, request.url.path, settings)
            if protected and not settings.receipt_standby.strip():
                metrics.record_request(method=request.method, route="receipt_pending", status=503,
                                       duration_seconds=time.perf_counter()-started)
                return receipt_unavailable()
            response = await call_next(request)
            if protected and 200 <= response.status_code < 300 and not await receipts.confirmed(settings):
                response = receipt_unavailable()
        except Exception:
            route = getattr(request.scope.get("route"), "path", "unmatched")
            metrics.record_request(method=request.method, route=route, status=500,
                                   duration_seconds=time.perf_counter()-started)
            await record_sensitive_request(request, route, 500, time.perf_counter() - started)
            raise
        duration = time.perf_counter() - started
        route = request.scope.get("route")
        route_path = getattr(route, "path", None) or "unmatched"
        await record_sensitive_request(request, route_path, response.status_code, duration)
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
                    "path": route_path,
                    "category": "technical",
                    "status": response.status_code,
                    "duration_ms": round(duration * 1000, 2),
                }
            },
        )
        if "authorization" in request.headers or request.url.path.startswith(
            settings.api_v1_prefix + "/auth/"
        ):
            response.headers["Cache-Control"] = "private, no-store"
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
app.include_router(database_api.router, prefix=settings.api_v1_prefix)


@app.exception_handler(vault.Problem)
async def backup_problem(request: Request, exc: vault.Problem):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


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
        headers=exc.headers,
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
    logger.error(
        "Unhandled %s on %s %s",
        type(exc).__name__,
        request.method,
        getattr(request.scope.get("route"), "path", "unmatched"),
        extra={"extra_fields": {"request_id": getattr(request.state, "request_id", "")}},
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error", "code": "internal_error"})


@app.get("/health/maintenance", tags=["Health"])
async def maintenance_status():
    return JSONResponse(await cluster_maintenance.current(settings), headers={"Cache-Control": "no-store"})


@app.get("/health/live", tags=["Health"])
async def liveness():
    return {"status": "alive"}


@app.get("/health/metrics", tags=["Health"])
async def request_metrics():
    return metrics.snapshot()


async def _probe_database():
    from sqlalchemy import text

    from app.core.database import engine

    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
        if receipts.required(settings):
            if not settings.receipt_standby.strip():
                raise RuntimeError("Missing receipt standby")
            await receipts.wait_replay(connection, settings.receipt_standby)


async def _probe_redis():
    from redis.asyncio import Redis

    from app.core.rate_limit import get_rate_limit_pool

    async with Redis(connection_pool=get_rate_limit_pool()) as redis:
        if not await redis.ping():
            raise RuntimeError("Redis ping unsuccessful")


@app.get("/health/ready", tags=["Health"])
async def readiness(request: Request):
    # Keep liveness independent and never log connection strings or exception bodies.
    async def check(name, probe):
        try:
            await asyncio.wait_for(probe(), timeout=2)
            return None
        except Exception:  # noqa: BLE001 - health reports dependency names only
            return name

    failures = tuple(filter(None, await asyncio.gather(
        check("database", _probe_database), check("redis", _probe_redis),
    )))
    previous = getattr(request.app.state, "unavailable_dependencies", ())
    if failures != previous:
        request.app.state.unavailable_dependencies = failures
        logger.log(
            logging.WARNING if failures else logging.INFO,
            "readiness degraded" if failures else "readiness recovered",
            extra={"extra_fields": {"unavailable": failures, "previous": previous}},
        )
    if failures:
        return JSONResponse({"status": "unavailable"}, status_code=503,
                            headers={"Cache-Control": "no-store"})
    return JSONResponse({"status": "ready"}, headers={"Cache-Control": "no-store"})


async def _probe_cluster():
    from app.core.database import AsyncSessionLocal
    from app.services.storage_profile_service import get_active_target

    if (await cluster_maintenance.current(settings)).get("mode") == "restore":
        raise RuntimeError("Maintenance")
    if settings.cluster_node:
        async with AsyncSessionLocal() as session:
            await get_active_target(session)


@app.get("/health/lb", tags=["Health"])
async def load_balancer(request: Request):
    try:
        async with asyncio.timeout(3):
            response, _ = await asyncio.gather(readiness(request), _probe_cluster())
            return response
    except Exception:  # noqa: BLE001 - do not expose probe errors to the load balancer
        return JSONResponse({"status": "unavailable"}, status_code=503,
                            headers={"Cache-Control": "no-store"})
