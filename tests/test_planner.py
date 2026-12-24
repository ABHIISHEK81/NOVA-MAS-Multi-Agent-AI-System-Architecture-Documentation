import asyncio

import pytest

from backend.agents.planner import Planner


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Help me debug this function", "code"),
        ("Summarize the history of the moon landing", "research"),
        ("Build me a website for a local bakery", "builder"),
        ("Help me create my profile", "research"),
    ],
)
def test_planner_routes_query(query: str, expected: str) -> None:
    subtasks = asyncio.run(Planner().plan(query))
    assert len(subtasks) == 1
    assert subtasks[0].agent_type == expected


def test_planner_build_mode_selects_builder() -> None:
    subtasks = asyncio.run(Planner().plan("A simple personal portfolio", mode="build"))
    assert subtasks[0].agent_type == "builder"
