"""Floor area and volume for each room, and a total for each storey."""

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfArea, UnitOfVolume
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import slugify

from . import HomeScanEntry
from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: HomeScanEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Make the devices and sensors match the plan. This runs again for every new plan."""
    devices, data = dr.async_get(hass), entry.runtime_data
    home = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "home")},
        name="HomeScan",
        entry_type=dr.DeviceEntryType.SERVICE,
    )
    storeys = data.saved["plan"]["storeys"] if data.saved else []
    sensors: list[SizeSensor] = []
    rooms: dict[str, dr.ChildDeviceEntry] = {}
    placed: dict[str, str | None] = {}

    for storey in storeys:
        for room in storey["rooms"]:
            device = devices.async_get_or_create_child(
                config_entry_id=entry.entry_id,
                identifiers={(DOMAIN, f"room/{room['id']}")},
                name=room["name"],
                parent_device_id=home.id,
            )
            rooms[room["id"]], placed[room["id"]] = _put_in_area(hass, device, room, data.saved["placed"].get(room["id"]))
            sensors += [
                SizeSensor(
                    rooms[room["id"]],
                    room["name"],
                    f"{room['id']}/floor_area",
                    "floor_area",
                    room["floor_area"],
                    room["estimated"],
                ),
                SizeSensor(rooms[room["id"]], room["name"], f"{room['id']}/volume", "volume", room["volume"], room["estimated"]),
            ]
        sizes = [room["floor_area"] for room in storey["rooms"]]
        sensors.append(
            SizeSensor(
                home,
                f"HomeScan {storey['name']}",
                f"storey/{storey['id']}/floor_area",
                "storey_floor_area",
                # A total that's missing a room would look right and be wrong.
                None if None in sizes or not sizes else sum(sizes),
                any(room["estimated"] for room in storey["rooms"]),
                {"storey": storey["name"]},
            )
        )

    if data.saved and placed != data.saved["placed"]:
        data.saved["placed"] = placed
        await data.store.async_save(data.saved)

    # A room that has left the plan takes its device and sensors with it. If it comes back, Home Assistant gives them
    # their old names back.
    for device in dr.async_child_entries_for_config_entry(devices, entry.entry_id):
        if device.id not in {kept.id for kept in rooms.values()}:
            devices.async_remove_device(device.id)
    entities, kept_ids = er.async_get(hass), {sensor.unique_id for sensor in sensors}
    for entity in er.async_entries_for_config_entry(entities, entry.entry_id):
        if entity.unique_id not in kept_ids:
            entities.async_remove(entity.entity_id)

    async_add_entities(sensors)


@callback
def _put_in_area(
    hass: HomeAssistant, device: dr.ChildDeviceEntry, room: dict[str, Any], last: str | None
) -> tuple[dr.ChildDeviceEntry, str | None]:
    """Put a room's device in the room's area, and return it with that area. Never makes an area."""
    areas = ar.async_get(hass)
    area = next((area_id for area_id in room["areas"] if areas.async_get_area(area_id)), None)
    if area is None and (same_name := areas.async_get_area_by_name(room["name"])):
        area = same_name.id
    if area is None or area == device.area_id:
        return device, area
    # Someone has moved it by hand, so leave it there.
    if device.area_id not in (None, last):
        return device, last
    return dr.async_get(hass).async_update_child_device(device.id, area_id=area), area


class SizeSensor(SensorEntity):
    """A size from the plan. It only changes when the plan does."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_suggested_display_precision = 1

    def __init__(
        self,
        device: dr.AnyDeviceEntry,
        place: str,
        unique_id: str,
        kind: str,
        size: float | None,
        estimated: bool,
        placeholders: dict[str, str] | None = None,
    ) -> None:
        """Set up the sensor."""
        self.device_entry = device
        # Only for a new sensor. Left to itself, Home Assistant makes sensor.garage_garage_volume for a garage in the garage.
        self.entity_id = f"sensor.{slugify(place)}_{'volume' if kind == 'volume' else 'floor_area'}"
        self._attr_unique_id = unique_id
        self._attr_translation_key = kind
        self._attr_translation_placeholders = placeholders or {}
        self._attr_native_value = size
        self._attr_extra_state_attributes = {"estimated": estimated}
        if kind == "volume":
            self._attr_device_class = SensorDeviceClass.VOLUME
            self._attr_native_unit_of_measurement = UnitOfVolume.CUBIC_METERS
        else:
            self._attr_device_class = SensorDeviceClass.AREA
            self._attr_native_unit_of_measurement = UnitOfArea.SQUARE_METERS
