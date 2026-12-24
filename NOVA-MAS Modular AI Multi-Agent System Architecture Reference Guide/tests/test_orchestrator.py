import asyncio

from backend.agents.orchestrator import Orchestrator
from backend.agents.router import Router
from backend.schemas.task_schema import ChatRequest, Subtask


class FakePlanner:
    async def plan(self, query: str) -> list[Subtask]:
        return [Subtask(id="task-1", description=query, agent_type="research")]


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
