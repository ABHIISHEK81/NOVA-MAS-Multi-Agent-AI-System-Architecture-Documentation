import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from openai import AsyncOpenAI
from fastapi.staticfiles import StaticFiles

from backend.agents.orchestrator import Orchestrator
from backend.agents.planner import Planner
from backend.agents.router import Router
from backend.agents.specialized.code_agent import CodeAgent
from backend.agents.specialized.research_agent import ResearchAgent
from backend.config import settings
from backend.database import dispose_database
from backend.memory.user_profile import get_user_profile
from backend.models.user import User
from backend.routes.auth import router as auth_router
from backend.routes.profile import router as profile_router
from backend.schemas.task_schema import ChatRequest, ChatResponse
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
    api_key = (
        settings.openai_api_key.get_secret_value()
        if settings.openai_api_key
        else ""
    )
    client = None
    if api_key:
        client = AsyncOpenAI(api_key=api_key)
        agents = {
            "code": CodeAgent("code", client, settings.openai_model),
            "research": ResearchAgent("research", client, settings.openai_model),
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
            detail="Set OPENAI_API_KEY to enable chat.",
        )
    profile = await get_user_profile(user.id) if user else None
    return await orchestrator.handle(payload, user_profile=profile)


frontend_path = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
