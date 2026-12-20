from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.services.pair_guard import pair_matches

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.device import router as device_router
from app.api.files import router as files_router
from app.api.handoff import router as handoff_router
from app.api.assistant import router as assistant_router
from app.api.jobs_api import router as jobs_router
from app.api.knowledge import router as knowledge_router
from app.api.meetings import router as meetings_router
from app.api.household import router as household_router
from app.api.pilot import router as pilot_router
from app.api.privacy import router as privacy_router
from app.api.identity import router as identity_router
from app.api.memory import router as memory_router
from app.api.messages import router as messages_router
from app.api.onboarding import router as onboarding_router
from app.api.relay import router as relay_router
from app.api.schedule import router as schedule_router
from app.api.studio import router as studio_router
from app.api.sync import router as sync_router
from app.api.voice import router as voice_router
from app.db import make_engine, upgrade_database
from app.errors import IdentityError
from app.settings import Settings
from app.services.identity_service import IdentityService

_ERROR_STATUS = {
    "not_authenticated": 401,
    "untrusted_channel": 403,
    "invariant": 403,
    "reauth_required": 403,
    "undo_window": 409,
    "nothing_to_undo": 409,
    "profile_missing": 404,
    "invalid_name": 422,
    "blocked_name": 422,
    "no_name_available": 409,
    "onboarding_missing": 404,
    "invalid_personality": 422,
    "invalid_action": 400,
    "onboarding_complete": 409,
    "account_exists": 409,
    "device_revoked": 401,
    "device_unpaired": 403,
    "needs_confirmation": 409,
    "feature_disabled": 403,
    "wake_collision": 409,
    "child_restricted": 403,
    "naming_policy": 422,
    "plan_limit": 402,
    "confirmation_required": 409,
}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        upgrade_database(settings.database_url)
        engine = make_engine(settings.database_url)
        from sqlalchemy.orm import sessionmaker

        app.state.engine = engine
        app.state.session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        app.state.identity_service = IdentityService(
            rate_limit_per_day=settings.rename_rate_limit_per_day,
            undo_window=timedelta(minutes=settings.undo_window_minutes),
        )
        try:
            from app.services.studio import refresh_openrouter_models

            refresh_openrouter_models()
        except Exception:
            import logging

            logging.getLogger("jerry.studio").exception("OpenRouter model discovery failed at startup")
        yield
        engine.dispose()

    app = FastAPI(title="JERRY", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"https?://(127\.0\.0\.1|localhost)(:\d+)?$",
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(IdentityError)
    async def on_identity_error(_request, exc: IdentityError):
        return JSONResponse(
            {"error": exc.code, "message": str(exc)},
            status_code=_ERROR_STATUS.get(exc.code, 400),
        )

    @app.middleware("http")
    async def require_pair_token(request: Request, call_next):
        if request.url.path.startswith("/api/assistant") and not pair_matches(request.headers.get("x-jerry-pair")):
            return JSONResponse({"error": "pairing_required"}, status_code=401)
        return await call_next(request)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "service": "jerry"}

    @app.get("/media/{token}")
    def media(token: str):
        from fastapi.responses import FileResponse

        from app.services.media_host import take_media

        path = take_media(token)
        if path is None:
            return JSONResponse({"error": "expired"}, status_code=404)
        return FileResponse(path, media_type="video/mp4")

    app.include_router(auth_router)
    app.include_router(identity_router)
    app.include_router(onboarding_router)
    app.include_router(voice_router)
    app.include_router(sync_router)
    app.include_router(relay_router)
    app.include_router(household_router)
    app.include_router(privacy_router)
    app.include_router(chat_router)
    app.include_router(schedule_router)
    app.include_router(messages_router)
    app.include_router(device_router)
    app.include_router(files_router)
    app.include_router(memory_router)
    app.include_router(studio_router)
    app.include_router(pilot_router)
    app.include_router(handoff_router)
    app.include_router(knowledge_router)
    app.include_router(meetings_router)
    app.include_router(assistant_router)
    app.include_router(jobs_router)
    return app


app = create_app()
