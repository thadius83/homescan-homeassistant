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
    if not 0 <= value <= 100_000 or not math.isfinite(value):
        raise probatio.Invalid("expected 0 to 100,000")
    return float(value)


def _point(value: Any) -> list:
    if not isinstance(value, list) or len(value) != 2 or not all(
        type(n) in (int, float) and -100_000 <= n <= 100_000 and math.isfinite(n) for n in value
    ):
        raise probatio.Invalid("expected two finite plan coordinates")
    return value


def _shape(minimum, maximum=None):
    def shape(value):
        if not isinstance(value, list) or len(value) < minimum or (maximum and len(value) > maximum):
            raise probatio.Invalid("wrong number of points")
        return [_point(p) for p in value]

    return shape


_LAYOUT = {
    probatio.Required("floors"): [_shape(3)],
    probatio.Required("walls"): [_shape(2, 2)],
    probatio.Required("doors"): [_shape(2, 2)],
    probatio.Required("windows"): [_shape(2, 2)],
    probatio.Required("openings"): [_shape(2, 2)],
    probatio.Required("furniture"): [_shape(3)],
    probatio.Required("stairs"): [{
        probatio.Required("outline"): _shape(4, 4),
        probatio.Optional("destination"): _text,
    }],
    probatio.Required("marks"): [{
        probatio.Required("at"): _point,
        probatio.Required("kind"): probatio.In(["light", "sensor", "vent", "other"]),
        probatio.Required("control"): probatio.In(["show", "default", "single"]),
        probatio.Required("always_on"): bool,
        probatio.Optional("entity"): _text,
        probatio.Optional("device"): _text,
        probatio.Optional("meter"): _text,
        probatio.Optional("group"): _text,
    }],
}


_PLAN = probatio.Schema(
    {
        probatio.Required("id"): _text,
        probatio.Optional("house"): _text,
        probatio.Required("storeys"): [
            {
                probatio.Required("id"): _text,
                probatio.Required("name"): _text,
                probatio.Optional("level"): int,
                probatio.Optional("floor"): _text,
                probatio.Required("rooms"): [
                    {
                        probatio.Required("id"): _text,
                        probatio.Required("name"): _text,
                        probatio.Required("floor_area"): _size,
                        probatio.Required("volume"): _size,
                        probatio.Required("estimated"): bool,
                        # Home Assistant's area IDs, main one first.
                        probatio.Required("areas"): [_text],
                        probatio.Optional("layout"): _LAYOUT,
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
    floors = {floor["id"] for floor in plan["storeys"]}
    meters = {plan.get("house")}
    for floor in plan["storeys"]:
        if "level" in floor and (type(floor["level"]) is not int or abs(floor["level"]) > 10_000):
            raise BadPlan("Invalid floor level")
        for room in floor["rooms"]:
            layout = room.get("layout", {})
            for stair in layout.get("stairs", []):
                if "destination" in stair and stair["destination"] not in floors - {floor["id"]}:
                    raise BadPlan("The stairs must lead to another floor")
            for mark in layout.get("marks", []):
                if "meter" in mark:
                    if mark["meter"] in meters:
                        raise BadPlan("Choose each power reading only once")
                    meters.add(mark["meter"])
    return plan
