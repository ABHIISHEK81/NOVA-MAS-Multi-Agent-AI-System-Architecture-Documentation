from backend.agents.base_agent import BaseAgent


class BuilderAgent(BaseAgent):
    async def respond(
        self,
        query: str,
        user_profile: dict[str, str | bool] | None = None,
    ) -> str:
        content = await self.complete(
            instructions=(
                "You are NOVA-MAS's website builder. Return one complete, self-contained "
                "HTML5 document with inline CSS and JavaScript. Do not use markdown fences, "
                "external scripts, external stylesheets, or remote assets. Make the result "
                "responsive and accessible. Output only the HTML document; do not include "
                "explanations before or after it."
            ),
            query=query,
            user_profile=user_profile,
        )
        content = content.strip()
        if content.startswith("```"):
            lines = content.splitlines()
            if lines[-1].strip() == "```":
                content = "\n".join(lines[1:-1]).strip()
        if "<html" not in content.lower() or "</html>" not in content.lower():
            raise RuntimeError("The website builder did not return a complete HTML document.")
        return content
