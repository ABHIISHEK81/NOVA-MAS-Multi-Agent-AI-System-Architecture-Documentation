from backend.agents.base_agent import BaseAgent
from backend.schemas.task_schema import Subtask


class Router:
    def __init__(self, agents: dict[str, BaseAgent]) -> None:
        self.agents = agents

    def route(self, subtask: Subtask) -> BaseAgent:
        try:
            return self.agents[subtask.agent_type]
        except KeyError as exc:
            raise ValueError(f"No agent registered for type '{subtask.agent_type}'") from exc
