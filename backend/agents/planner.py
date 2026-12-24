from backend.schemas.task_schema import Subtask


class Planner:
    async def plan(self, query: str, mode: str = "chat") -> list[Subtask]:
        normalized = query.lower()
        website_keywords = (
            "website",
            "web app",
            "landing page",
            "portfolio",
            "web page",
            "build a site",
            "create a site",
        )
        code_keywords = (
            "code",
            "program",
            "debug",
            "error",
            "function",
            "script",
            "software",
            "implement",
        )
        if mode == "build" or any(word in normalized for word in website_keywords):
            agent_type = "builder"
        elif any(word in normalized for word in code_keywords):
            agent_type = "code"
        else:
            agent_type = "research"
        return [
            Subtask(
                id="task-1",
                description=query,
                agent_type=agent_type,
            )
        ]
