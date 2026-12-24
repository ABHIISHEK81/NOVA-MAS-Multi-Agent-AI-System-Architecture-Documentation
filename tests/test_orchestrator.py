import asyncio

from backend.agents.orchestrator import Orchestrator
from backend.agents.router import Router
from backend.schemas.task_schema import ChatRequest, Subtask


class FakePlanner:
    async def plan(self, query: str, mode: str = "chat") -> list[Subtask]:
        agent_type = "builder" if mode == "build" else "research"
        return [Subtask(id="task-1", description=query, agent_type=agent_type)]


class FakeAgent:
    name = "research"

    async def respond(
        self,
        query: str,
        user_profile: dict[str, str | bool] | None = None,
    ) -> str:
        if user_profile:
            return f"Handled for {user_profile['profession']}: {query}"
        return f"Handled: {query}"


class FakeBuilderAgent:
    name = "builder"

    async def respond(
        self,
        query: str,
        user_profile: dict[str, str | bool] | None = None,
    ) -> str:
        return "<!doctype html><html><head></head><body>Built</body></html>"


def test_orchestrator_routes_and_returns_agent_result() -> None:
    orchestrator = Orchestrator(
        FakePlanner(),
        Router({"research": FakeAgent()}),
    )

    result = asyncio.run(
        orchestrator.handle(
            ChatRequest(query="Summarize this topic", conversation_id="conversation-1")
        )
    )

    assert result.conversation_id == "conversation-1"
    assert result.agent == "research"
    assert result.answer == "Handled: Summarize this topic"


def test_orchestrator_passes_profile_to_routed_agent() -> None:
    orchestrator = Orchestrator(
        FakePlanner(),
        Router({"research": FakeAgent()}),
    )

    result = asyncio.run(
        orchestrator.handle(
            ChatRequest(query="Summarize this topic"),
            user_profile={
                "profession": "Researcher",
                "goal": "Prepare a literature review",
                "preferred_response_mode": "educational",
                "is_profile_complete": True,
            },
        )
    )

    assert result.answer == "Handled for Researcher: Summarize this topic"


def test_orchestrator_returns_builder_artifact_for_build_mode() -> None:
    orchestrator = Orchestrator(
        FakePlanner(),
        Router({"builder": FakeBuilderAgent()}),
    )

    result = asyncio.run(
        orchestrator.handle(ChatRequest(query="Build a bakery site", mode="build"))
    )

    assert result.agent == "builder"
    assert result.artifact is not None
    assert result.artifact.kind == "website"
    assert "<html>" in result.artifact.content
