"""The commands the app uses, over the connection it already has."""

from copy import deepcopy
from typing import Any

import probatio
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .changes import review
from .const import CONF_USER_ID, DOMAIN, PLAN_FORMAT, RELOADING_PLAN
from .plan import BadPlan, check_plan


@callback
def async_setup(hass: HomeAssistant) -> None:
    """Register the commands."""
    websocket_api.async_register_command(hass, ws_info)
    websocket_api.async_register_command(hass, ws_save_plan)
    websocket_api.async_register_command(hass, ws_get_plan)
    websocket_api.async_register_command(hass, ws_changes)


def _paired_entry(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]):
    """Return the entry if this user is the paired one. Otherwise answer with an error and return None."""
    entry = next(iter(hass.config_entries.async_entries(DOMAIN)), None)
    # Even an admin is refused. Whoever sets HomeScan up picks the one user who may ask.
    if entry is None or connection.user.id != entry.data[CONF_USER_ID]:
        connection.send_error(msg["id"], "not_paired", "HomeScan isn't set up for this user")
        return None
    if entry not in hass.config_entries.async_loaded_entries(DOMAIN):
        connection.send_error(msg["id"], "not_ready", "HomeScan isn't running")
        return None
    return entry


def _summary(entry) -> dict[str, Any]:
    saved = entry.runtime_data.saved
    return {
        "dashboard": True,
        "allow_changes": entry.data.get("allow_changes", False),
        "format": PLAN_FORMAT,
        "plan": saved and {"id": saved["plan"]["id"], "revision": saved["revision"], "saved_at": saved["saved_at"]},
    }


@websocket_api.websocket_command({probatio.Required("type"): "homescan/info"})
@websocket_api.async_response
async def ws_info(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Say which plan layout this version reads, and which plan it has."""
    async with hass.data[DOMAIN]:
        if entry := _paired_entry(hass, connection, msg):
            connection.send_result(msg["id"], _summary(entry))


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "homescan/plan/save",
        probatio.Required("format"): int,
        probatio.Required("plan"): object,
        # Needed to swap one home's plan for another's, because that removes the first one's rooms.
        probatio.Optional("replace", default=False): bool,
        probatio.Optional("expected_revision"): int,
    }
)
@websocket_api.async_response
async def ws_save_plan(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Keep a new plan. Until it has passed every check, the last good one stays."""
    # One at a time: a second plan waits until the first one's sensors are up.
    async with hass.data[DOMAIN]:
        if not (entry := _paired_entry(hass, connection, msg)):
            return
        if msg["format"] != PLAN_FORMAT:
            connection.send_error(msg["id"], "wrong_format", f"This version of HomeScan reads plan format {PLAN_FORMAT}")
            return
        try:
            plan = check_plan(msg["plan"])
        except BadPlan as err:
            connection.send_error(msg["id"], "bad_plan", str(err))
            return

        old = entry.runtime_data.saved
        if "expected_revision" in msg and msg["expected_revision"] != (old["revision"] if old else 0):
            connection.send_error(msg["id"], "stale", "The plan changed. Review it before sending again.")
            return
        if old and old["plan"]["id"] != plan["id"] and not msg["replace"]:
            connection.send_error(msg["id"], "different_plan", "Home Assistant has a different plan")
            return
        if old is None or old["plan"] != plan:
            saved = {
                "plan": plan,
                "revision": old["revision"] + 1 if old else 1,
                "saved_at": dt_util.utcnow().isoformat(),
                "placed": old["placed"] if old else {},
                "moves": old.get("moves", {}) if old else {},
            }
            await entry.runtime_data.store.async_save(saved)
            # Keep the sidebar mounted while the room sensors are refreshed.
            hass.data[RELOADING_PLAN] = entry.entry_id
            try:
                if not await hass.config_entries.async_reload(entry.entry_id):
                    connection.send_error(msg["id"], "not_ready", "Could not reload HomeScan")
                    return
            finally:
                hass.data.pop(RELOADING_PLAN, None)
            # Home Assistant only logs a failed write, so go by what came back from the file.
            if not entry.runtime_data.saved or entry.runtime_data.saved["revision"] != saved["revision"]:
                connection.send_error(msg["id"], "not_saved", "Home Assistant couldn't save the plan")
                return
            hass.bus.async_fire("homescan_plan_updated")
        connection.send_result(msg["id"], _summary(entry))


@websocket_api.websocket_command({probatio.Required("type"): "homescan/plan/get"})
@websocket_api.async_response
async def ws_get_plan(hass, connection, msg):
    """Read the sidebar drawing as the viewer. Never send the private store or privileged state."""
    async with hass.data[DOMAIN]:
        entry = next(iter(hass.config_entries.async_loaded_entries(DOMAIN)), None)
        if not entry or not (saved := entry.runtime_data.saved):
            connection.send_result(msg["id"], None)
            return
        registry = er.async_get(hass)

        def resolve(key):
            entity = registry.async_get(key)
            if entity and entity.id == key and connection.user.permissions.check_entity(entity.entity_id, POLICY_READ):
                return entity.entity_id
            return None

        plan = deepcopy(saved["plan"])
        if "house" in plan:
            plan["house"] = resolve(plan["house"])
        for floor in plan["storeys"]:
            floor.pop("floor", None)
            for room in floor["rooms"]:
                room.pop("areas", None)
                for mark in room.get("layout", {}).get("marks", []):
                    mark.pop("device", None)
                    for field in ("entity", "meter"):
                        if field in mark:
                            mark[field] = resolve(mark[field])
        connection.send_result(msg["id"], plan)


@websocket_api.websocket_command({
    probatio.Required("type"): "homescan/changes",
    probatio.Required("plan_id"): str,
    probatio.Required("revision"): int,
    probatio.Required("selected"): [str],
})
@websocket_api.async_response
async def ws_changes(hass, connection, msg):
    """Only the paired user, and only while a HA admin explicitly allows it."""
    async with hass.data[DOMAIN]:
        if not (entry := _paired_entry(hass, connection, msg)):
            return
        if not entry.data.get("allow_changes", False):
            connection.send_error(msg["id"], "disabled", "An administrator must enable changes in HomeScan first.")
            return
        saved = entry.runtime_data.saved
        if not saved or saved["plan"]["id"] != msg["plan_id"] or saved["revision"] != msg["revision"]:
            connection.send_error(msg["id"], "stale", "The saved plan changed. Review the changes again.")
            return
        result = review(hass, saved, msg["selected"])
        if result["results"]:
            await entry.runtime_data.store.async_save(saved)
        connection.send_result(msg["id"], result)
