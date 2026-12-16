"""The only actions selectable from structured goal proposals are read-only filters."""

import os
from pydantic import BaseModel, Field
from .domain import Criteria


class Search(BaseModel, extra="forbid"):
    criteria: Criteria
    category: str = Field(max_length=60)


def research(request: Search) -> bool:
    """Research programmes and internships in the verified catalogue."""
    return request.category.startswith("research")


def scholarships(request: Search) -> bool:
    """Financial awards in the shared catalogue."""
    return request.category == "scholarship"


def catalogue(request: Search) -> bool:
    """All approved catalogue categories."""
    return True


REGISTRY = {f.__name__: f for f in (research, scholarships, catalogue)}


def plan(criteria: Criteria):
    names = list(dict.fromkeys(criteria.tools or ["catalogue"]))
    if len(names) > int(os.getenv("SCOUT_MAX_STEPS", "10")):
        raise ValueError("Tool budget exceeded")
    return [REGISTRY[name] for name in names]
