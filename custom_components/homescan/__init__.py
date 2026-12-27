"""HomeScan: a scanned home's rooms and sizes in Home Assistant."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from . import websocket
from .const import DOMAIN, RELOADING_PLAN

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type HomeScanEntry = ConfigEntry[HomeScanData]


@dataclass
class HomeScanData:
    """The last good plan, and where it's kept.

    `saved` has "plan", "revision", "saved_at" and "placed", the area each room's device was last put in.
    """

    store: Store[dict[str, Any]]
    saved: dict[str, Any] | None


def plan_store(hass: HomeAssistant, entry: ConfigEntry) -> Store[dict[str, Any]]:
    """Return the plan's file. It describes a home, so only Home Assistant's own user can read it."""
    return Store(hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True, atomic_writes=True)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the commands the app uses."""
    hass.data[DOMAIN] = asyncio.Lock()
    await hass.http.async_register_static_paths(
        [StaticPathConfig("/homescan-panel.js", str(Path(__file__).with_name("panel.js")), False)]
    )
    websocket.async_setup(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HomeScanEntry) -> bool:
    """Set up HomeScan from the last good plan."""
    store = plan_store(hass, entry)
    entry.runtime_data = HomeScanData(store, await store.async_load())
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])
    if hass.data.get(RELOADING_PLAN) == entry.entry_id:
        return True
    await panel_custom.async_register_panel(
        hass, frontend_url_path=DOMAIN, webcomponent_name="homescan-panel", sidebar_title="HomeScan",
        sidebar_icon="mdi:floor-plan", module_url="/homescan-panel.js", require_admin=False, embed_iframe=False,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HomeScanEntry) -> bool:
    """Unload HomeScan."""
    if not await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR]):
        return False
    if hass.data.get(RELOADING_PLAN) != entry.entry_id:
        frontend.async_remove_panel(hass, DOMAIN)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: HomeScanEntry) -> None:
    """Delete the plan. Home Assistant removes the devices and sensors itself."""
    await plan_store(hass, entry).async_remove()
