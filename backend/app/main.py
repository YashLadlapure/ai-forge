"""FastAPI application factory."""

import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import (
    ai,
    analytics,
    auth,
    engineering,
    github,
    org,
    projects,
    quality,
    rag,
    sdlc,
    workspace,
)
from app.core.config import get_settings
from app.core.db import get_engine, get_session_factory
from app.core.errors import register_exception_handlers
from app.core.logging import client_ip_var, configure_logging, request_id_var
from app.services import ai as ai_service

log = logging.getLogger("aiforge.http")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if get_settings().env != "test":
        try:
            with get_session_factory()() as session:
                n = ai_service.fail_interrupted(session)
            if n:
                log.warning("marked %d interrupted agent runs as failed", n)
        except Exception:  # noqa: BLE001 - the API must still start if the database is not ready yet
            log.warning("could not clean up interrupted agent runs")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    app = FastAPI(
        title="AI-FORGE API",
        version="0.8.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    # Background agent runs open their own sessions through this (tests replace it).
    app.state.session_factory = get_session_factory
    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = uuid.uuid4().hex
        request_id_var.set(rid)
        client_ip_var.set(request.client.host if request.client else None)
        length = request.headers.get("content-length")
        limit = (
            settings.max_upload_bytes + 100_000
            if request.url.path.endswith("/documents")
            else settings.max_request_bytes
        )
        if length and length.isdigit() and int(length) > limit:
            return JSONResponse(
                {
                    "error": {
                        "code": "payload_too_large",
                        "message": "Request body too large",
                        "details": None,
                        "request_id": rid,
                    }
                },
                status_code=413,
            )
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        log.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return response

    api = APIRouter(prefix="/api/v1")
    api.include_router(auth.router)
    api.include_router(auth.me_router)
    api.include_router(org.router)
    api.include_router(projects.router)
    api.include_router(workspace.router)
    api.include_router(sdlc.router)
    api.include_router(ai.router)
    api.include_router(rag.router)
    api.include_router(engineering.router)
    api.include_router(github.router)
    api.include_router(quality.router)
    api.include_router(analytics.router)
    app.include_router(api)

    @app.get("/health/live", tags=["health"])
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    def ready() -> JSONResponse:
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001 - report only that the dependency is down
            log.warning("readiness check failed: database unreachable")
            return JSONResponse({"status": "unavailable", "database": "down"}, status_code=503)
        return JSONResponse({"status": "ok", "database": "up"})

    return app


app = create_app()
