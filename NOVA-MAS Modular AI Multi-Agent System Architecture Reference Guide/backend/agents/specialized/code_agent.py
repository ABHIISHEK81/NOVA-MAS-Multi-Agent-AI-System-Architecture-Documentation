from backend.agents.base_agent import BaseAgent


class CodeAgent(BaseAgent):
    async def respond(
        self,
        query: str,
        user_profile: dict[str, str | bool] | None = None,
    ) -> str:
        return await self.complete(
            instructions=(
                "You are NOVA-MAS's software engineering agent. Give accurate, "
                "practical coding help. Explain assumptions and call out risks."
            ),
            query=query,
            user_profile=user_profile,
        )
