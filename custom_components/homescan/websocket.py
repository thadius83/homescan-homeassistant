"""The commands the app uses, over the connection it already has."""

from typing import Any

import probatio
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import CONF_USER_ID, DOMAIN, PLAN_FORMAT
from .plan import BadPlan, check_plan


@callback
def async_setup(hass: HomeAssistant) -> None:
    """Register the commands."""
    websocket_api.async_register_command(hass, ws_info)
    websocket_api.async_register_command(hass, ws_save_plan)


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


def _summary(saved: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "format": PLAN_FORMAT,
        "plan": saved and {"id": saved["plan"]["id"], "revision": saved["revision"], "saved_at": saved["saved_at"]},
    }


@websocket_api.websocket_command({probatio.Required("type"): "homescan/info"})
@websocket_api.async_response
async def ws_info(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Say which plan layout this version reads, and which plan it has."""
    async with hass.data[DOMAIN]:
        if entry := _paired_entry(hass, connection, msg):
            connection.send_result(msg["id"], _summary(entry.runtime_data.saved))


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "homescan/plan/save",
        probatio.Required("format"): int,
        probatio.Required("plan"): object,
        # Needed to swap one home's plan for another's, because that removes the first one's rooms.
        probatio.Optional("replace", default=False): bool,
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
        if old and old["plan"]["id"] != plan["id"] and not msg["replace"]:
            connection.send_error(msg["id"], "different_plan", "Home Assistant has a different plan")
            return
        if old is None or old["plan"] != plan:
            saved = {
                "plan": plan,
                "revision": old["revision"] + 1 if old else 1,
                "saved_at": dt_util.utcnow().isoformat(),
                "placed": old["placed"] if old else {},
            }
            await entry.runtime_data.store.async_save(saved)
            await hass.config_entries.async_reload(entry.entry_id)
            # Home Assistant only logs a failed write, so go by what came back from the file.
            if not entry.runtime_data.saved or entry.runtime_data.saved["revision"] != saved["revision"]:
                connection.send_error(msg["id"], "not_saved", "Home Assistant couldn't save the plan")
                return
        connection.send_result(msg["id"], _summary(entry.runtime_data.saved))
