"""HomeScan: a scanned home's rooms and sizes in Home Assistant."""

import asyncio
from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from . import websocket
from .const import DOMAIN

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
    websocket.async_setup(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HomeScanEntry) -> bool:
    """Set up HomeScan from the last good plan."""
    store = plan_store(hass, entry)
    entry.runtime_data = HomeScanData(store, await store.async_load())
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HomeScanEntry) -> bool:
    """Unload HomeScan."""
    return await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR])


async def async_remove_entry(hass: HomeAssistant, entry: HomeScanEntry) -> None:
    """Delete the plan. Home Assistant removes the devices and sensors itself."""
    await plan_store(hass, entry).async_remove()
