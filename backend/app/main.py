"""FastAPI application entry point.

Run:  uvicorn app.main:app --reload   (from the backend/ directory)
Docs: http://localhost:8000/docs
"""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import admin, auth, owner, portal
from app.core.config import get_settings
from app.exceptions import AlaalaError
from app.services import authorization_service as authz

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("alaala")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="MMK – Maalaala Mo Kaya · My Personal AI Diary",
        version="1.0.0",
        description="CS 413 Programming Languages final project. Access decisions are made by SWI-Prolog; "
                    "the legacy policy language compiles to Prolog facts.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )

    if settings.env == "production":
        settings.effective_secret()  # refuses to start without ALAALA_SECRET_KEY

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(AlaalaError)
    async def domain_error(_: Request, exc: AlaalaError):
        # internal detail goes to the log; only the public message goes to the client
        log.info("%s: %s", exc.code, exc.detail)
        body = {"error": {"code": exc.code, "message": exc.public_message}}
        if hasattr(exc, "to_dict") and exc.code.startswith("policy_") and exc.code != "policy_frozen":
            body["error"]["location"] = {"line": getattr(exc, "line", None), "column": getattr(exc, "column", None)}
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        fields = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"error": {"code": "validation_failed",
                                                                "message": "Some fields are invalid.",
                                                                "fields": fields}})

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception):
        log.exception("unhandled error on %s %s", _.method, _.url.path)
        return JSONResponse(status_code=500, content={"error": {"code": "internal_error",
                                                                "message": "Something went wrong. No information was shared."}})

    @app.get("/api/health", tags=["System health"])
    def health():
        st = authz.engine().status()
        ai_ok = settings.ai_provider == "mock" or bool(settings.ai_api_key)
        return {"status": "ok" if st.available and ai_ok else "degraded",
                "prolog": {"available": st.available, "version": st.version, "message": st.message},
                "authorization": "enforced" if st.available else "fail-closed (all access denied)",
                "ai_provider": settings.ai_provider,
                "ai_is_mock": settings.ai_provider == "mock",
                "ai_configured": settings.ai_provider == "mock" or bool(settings.ai_api_key),
                "simulation_enabled": settings.simulation_enabled,
                "env": settings.env}

    for r in (auth.router, owner.router, portal.router, admin.router):
        app.include_router(r)
    return app


app = create_app()
