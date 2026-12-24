import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import DBAPIError

from backend.agents.orchestrator import Orchestrator
from backend.agents.planner import Planner
from backend.agents.router import Router
from backend.agents.specialized.builder_agent import BuilderAgent
from backend.agents.specialized.code_agent import CodeAgent
from backend.agents.specialized.research_agent import ResearchAgent
from backend.config import settings
from backend.database import dispose_database
from backend.memory.user_profile import get_user_profile
from backend.models.user import User
from backend.routes.auth import router as auth_router
from backend.routes.profile import router as profile_router
from backend.schemas.task_schema import ChatRequest, ChatResponse
from backend.services.llm_client import (
    FallbackModelClient,
    GeminiModelClient,
    ModelClient,
    ModelProviderError,
    OpenAIModelClient,
)
from backend.services.jwt_service import get_optional_current_user

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    redis = Redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
        health_check_interval=30,
    )
    app.state.redis = redis
    primary = (
        GeminiModelClient(
            settings.gemini_api_key.get_secret_value(),
            settings.gemini_model,
        )
        if settings.gemini_api_key
        else None
    )
    fallback = (
        OpenAIModelClient(
            settings.openai_api_key.get_secret_value(),
            settings.openai_model,
        )
        if settings.openai_api_key
        else None
    )
    client: ModelClient | None = None
    if primary is not None and fallback is not None:
        client = FallbackModelClient(primary, fallback)
    elif primary is not None:
        client = primary
    elif fallback is not None:
        client = fallback

    if client is not None:
        agents = {
            "code": CodeAgent("code", client),
            "research": ResearchAgent("research", client),
            "builder": BuilderAgent("builder", client),
        }
        app.state.orchestrator = Orchestrator(Planner(), Router(agents))
    else:
        app.state.orchestrator = None
    try:
        yield
    finally:
        if client is not None:
            await client.close()
        await redis.aclose()
        await dispose_database()


app = FastAPI(title="NOVA-MAS", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.exception_handler(RedisError)
async def redis_unavailable_handler(request: Request, exc: RedisError) -> JSONResponse:
    logger.exception("Redis operation failed for %s", request.url.path)
    return JSONResponse(
        status_code=503,
        content={"detail": "Authentication storage is temporarily unavailable."},
    )


@app.exception_handler(DBAPIError)
async def database_unavailable_handler(
    request: Request,
    exc: DBAPIError,
) -> JSONResponse:
    logger.error(
        "Database request failed for %s (%s)",
        request.url.path,
        type(exc).__name__,
    )
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "The user database is unavailable or misconfigured. "
                "Check DATABASE_URL and apply database migrations."
            )
        },
    )


app.include_router(auth_router)
app.include_router(profile_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    request: Request,
    user: User | None = Depends(get_optional_current_user),
) -> ChatResponse:
    orchestrator = getattr(request.app.state, "orchestrator", None)
    if orchestrator is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Set GEMINI_API_KEY to enable chat; "
                "OPENAI_API_KEY can be configured as a fallback."
            ),
        )
    profile = await get_user_profile(user.id) if user else None
    try:
        return await orchestrator.handle(payload, user_profile=profile)
    except ModelProviderError as exc:
        provider = "Gemini" if exc.provider == "gemini" else "OpenAI"
        if exc.status_code in (401, 403):
            logger.error("%s rejected the configured API key", provider)
            raise HTTPException(
                status_code=503,
                detail=f"{provider} rejected its configured API key. Replace it and restart the server.",
            ) from exc
        if exc.status_code == 429:
            logger.warning("%s rate limit or quota reached", provider)
            raise HTTPException(
                status_code=429,
                detail=f"{provider} rate limit or quota reached. Check the project's billing and limits.",
            ) from exc
        if exc.status_code is None:
            logger.warning("Could not connect to %s", provider)
            raise HTTPException(
                status_code=503,
                detail=f"Could not connect to {provider}. Check the server's network connection.",
            ) from exc
        logger.error("%s returned status %s", provider, exc.status_code)
        raise HTTPException(
            status_code=502,
            detail=f"{provider} could not complete this request. Check the server logs.",
        ) from exc
    except RuntimeError as exc:
        logger.error("An agent could not return a usable result (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="NOVA's agent could not return a usable result. Check the server logs.",
        ) from exc


frontend_path = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
