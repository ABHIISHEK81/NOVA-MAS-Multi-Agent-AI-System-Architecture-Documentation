from uuid import uuid4

from backend.agents.planner import Planner
from backend.agents.router import Router
from backend.schemas.task_schema import BuildArtifact, ChatRequest, ChatResponse


class Orchestrator:
    def __init__(self, planner: Planner, router: Router) -> None:
        self.planner = planner
        self.router = router

    async def handle(
        self,
        request: ChatRequest,
        user_profile: dict[str, str | bool] | None = None,
    ) -> ChatResponse:
        subtasks = await self.planner.plan(request.query, mode=request.mode)
        if not subtasks:
            raise RuntimeError("Planner produced no subtasks")

        # The MVP executes the single planned task; parallel aggregation is a later step.
        subtask = subtasks[0]
        agent = self.router.route(subtask)
        content = await agent.respond(
            subtask.description,
            user_profile=user_profile,
        )
        artifact = None
        answer = content
        if subtask.agent_type == "builder":
            artifact = BuildArtifact(content=content)
            answer = "Your website is ready. Preview it below or download the HTML file."
        return ChatResponse(
            conversation_id=request.conversation_id or str(uuid4()),
            agent=agent.name,
            answer=answer,
            artifact=artifact,
        )
