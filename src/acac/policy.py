"""Answers one question: may this agent take this action?"""

from __future__ import annotations

from enum import Enum

from .config import Config


class Decision(Enum):
    ALLOW = "allow"
    APPROVAL = "needs approval"
    DENY = "deny"


def decide(config: Config, agent_id: str, action: str) -> Decision:
    agent = next((a for a in config.agents if a["id"] == agent_id), None)
    if agent is None:
        raise KeyError(f"unknown agent: {agent_id}")
    if action not in config.actions:
        raise KeyError(f"unknown action: {action}")
    role = config.roles[agent["role"]]
    if action in role["allow"]:
        return Decision.ALLOW
    if action in role["approval"]:
        return Decision.APPROVAL
    return Decision.DENY
