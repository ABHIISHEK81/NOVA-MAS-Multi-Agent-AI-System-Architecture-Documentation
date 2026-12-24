from backend.agents.base_agent import BaseAgent


class ResearchAgent(BaseAgent):
    async def respond(
        self,
        query: str,
        user_profile: dict[str, str | bool] | None = None,
    ) -> str:
        return await self.complete(
            instructions=(
                "You are NOVA-MAS's research assistant. Answer clearly, distinguish "
                "established facts from uncertainty, and do not invent citations."
            ),
            query=query,
            user_profile=user_profile,
        )
