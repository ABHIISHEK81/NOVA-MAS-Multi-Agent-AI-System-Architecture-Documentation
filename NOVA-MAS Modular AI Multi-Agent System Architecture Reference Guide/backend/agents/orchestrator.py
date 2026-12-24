from uuid import uuid4

from backend.agents.planner import Planner
from backend.agents.router import Router
from backend.schemas.task_schema import ChatRequest, ChatResponse


class Orchestrator:
    def __init__(self, planner: Planner, router: Router) -> None:
        self.planner = planner
        self.router = router

    async def handle(
        self,
        request: ChatRequest,
        user_profile: dict[str, str | bool] | None = None,
    ) -> ChatResponse:
        subtasks = await self.planner.plan(request.query)
        if not subtasks:
            raise RuntimeError("Planner produced no subtasks")

        # The MVP executes the single planned task; parallel aggregation is a later step.
        subtask = subtasks[0]
        agent = self.router.route(subtask)
        answer = await agent.respond(
            subtask.description,
            user_profile=user_profile,
        )
        return ChatResponse(
            conversation_id=request.conversation_id or str(uuid4()),
            agent=agent.name,
            answer=answer,
        )
