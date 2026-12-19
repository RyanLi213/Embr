"""Creates the FastAPI app and attaches the versioned routes."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from embr_api.chat.providers import build_chat_ai
from embr_api.chat.tracing import create_tracer_provider
from embr_api.core.config import Settings, get_settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.routes import about_you, chat, check_ins, health, me, news


async def _refused_without_repeating_it(request: Request, error: Exception) -> JSONResponse:
    """A 422 that says which field broke which rule, but never repeats what was sent.

    FastAPI's own 422 copies the sent value into the reply. For a check-in that
    can be a note full of health details, so it's left out here.
    """
    errors = error.errors() if isinstance(error, RequestValidationError) else []
    detail = [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in errors]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=jsonable_encoder({"detail": detail}),
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own settings; normally they come from the environment."""
    app_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Runs once at startup: open the database connection pool
        engine = create_engine(app_settings.database_url)
        app.state.session_factory = create_session_factory(engine)
        # Ask Embr's AI: Claude and Voyage, or the fakes in fake mode
        app.state.chat_ai = build_chat_ai(app_settings)
        # Langfuse traces of each chat question (None, so off, when its keys aren't set)
        tracer_provider = create_tracer_provider(app_settings)
        app.state.tracer_provider = tracer_provider
        yield
        # Runs once at shutdown: send any last traces, and close the pool cleanly
        if tracer_provider is not None:
            await asyncio.to_thread(tracer_provider.shutdown)
        await engine.dispose()

    app = FastAPI(title=app_settings.app_name, version=app_settings.version, lifespan=lifespan)
    app.dependency_overrides[get_settings] = lambda: app_settings
    app.add_exception_handler(RequestValidationError, _refused_without_repeating_it)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    v1 = APIRouter(prefix="/v1")
    v1.include_router(health.router)
    v1.include_router(me.router)
    v1.include_router(about_you.router)
    v1.include_router(check_ins.router)
    v1.include_router(chat.router)
    v1.include_router(news.router)
    app.include_router(v1)

    return app


app = create_app()
