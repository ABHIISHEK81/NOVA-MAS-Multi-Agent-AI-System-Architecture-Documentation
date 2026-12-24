from backend.schemas.task_schema import Subtask


class Planner:
    async def plan(self, query: str) -> list[Subtask]:
        normalized = query.lower()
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
        agent_type = "code" if any(word in normalized for word in code_keywords) else "research"
        return [
            Subtask(
                id="task-1",
                description=query,
                agent_type=agent_type,
            )
        ]
