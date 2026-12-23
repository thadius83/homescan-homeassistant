"""The plan the app sends, and what counts as a good one."""

import math
from typing import Any

import probatio
from homeassistant.helpers.json import json_bytes

from .const import MAX_PLAN_BYTES


class BadPlan(Exception):
    """The plan can't be used. The message says why."""


def _text(value: Any) -> str:
    if not isinstance(value, str) or not (value := value.strip()) or len(value) > 100:
        raise probatio.Invalid("expected 1 to 100 characters")
    return value


def _size(value: Any) -> float | None:
    """Return a size in metres. None is a room the app couldn't measure."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise probatio.Invalid("expected a number")
    if not math.isfinite(value) or not 0 <= value <= 100_000:
        raise probatio.Invalid("expected 0 to 100,000")
    return float(value)


_PLAN = probatio.Schema(
    {
        probatio.Required("id"): _text,
        probatio.Required("storeys"): [
            {
                probatio.Required("id"): _text,
                probatio.Required("name"): _text,
                probatio.Required("rooms"): [
                    {
                        probatio.Required("id"): _text,
                        probatio.Required("name"): _text,
                        probatio.Required("floor_area"): _size,
                        probatio.Required("volume"): _size,
                        probatio.Required("estimated"): bool,
                        # Home Assistant's area IDs, main one first.
                        probatio.Required("areas"): [_text],
                    }
                ],
            }
        ],
    }
)


def check_plan(plan: Any) -> dict[str, Any]:
    """Return a clean copy of the plan, or raise BadPlan."""
    if len(json_bytes(plan)) > MAX_PLAN_BYTES:
        raise BadPlan("The plan is too big")
    try:
        plan = _PLAN(plan)
    except probatio.Invalid as err:
        raise BadPlan(str(err)) from err
    for kind, ids in (
        ("storeys", [storey["id"] for storey in plan["storeys"]]),
        ("rooms", [room["id"] for storey in plan["storeys"] for room in storey["rooms"]]),
    ):
        if len(set(ids)) != len(ids):
            raise BadPlan(f"Two {kind} have the same ID")
    return plan
