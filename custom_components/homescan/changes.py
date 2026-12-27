"""Build the review list from the saved drawing and the current HA registries."""

from dataclasses import asdict, dataclass
from hashlib import sha256

from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers.json import json_bytes


@dataclass
class Change:
    """Only an exact match against a freshly built line can run."""

    kind: str
    key: str
    before: str | None
    after: str | int | None
    title: str
    undo: bool = False

    @property
    def id(self):
        return sha256(json_bytes(asdict(self))).hexdigest()

    @property
    def target(self):
        return f"{self.kind}/{self.key}"


def _changes(hass, saved):
    floors, areas = fr.async_get(hass), ar.async_get(hass)
    devices, entities = dr.async_get(hass), er.async_get(hass)
    proposals = {}
    destinations = {}

    def propose(change):
        # A device placed in two rooms has no unambiguous destination.
        if change.target in proposals and proposals[change.target] != change:
            proposals[change.target] = None
        else:
            proposals[change.target] = change

    def move(kind, key, label, old, new):
        target = f"{kind}/{key}"
        if destinations.setdefault(target, new) != new:
            proposals[target] = None
            return
        if old == new:
            return
        lookup = floors.async_get_floor if kind == "area" else areas.async_get_area
        existing = lookup(old) if old else None
        origin = existing.name if existing else "Unassigned"
        propose(Change(kind, key, old, new, f"{label}: {origin} → {lookup(new).name}"))

    for level in saved["plan"]["storeys"]:
        name = level["name"]
        floor = floors.async_get_floor(level["floor"]) if "floor" in level else floors.async_get_floor_by_name(name)
        if not floor:
            if "floor" not in level:
                number = level.get("level", 0)
                propose(Change("floor", name, None, number, f"Add floor {name} (level {number})"))
            continue
        for room in level["rooms"]:
            name = room["name"]
            matches = [areas.async_get_area(key) for key in room["areas"]] or [areas.async_get_area_by_name(name)]
            area = matches[0]
            if not area:
                if not room["areas"]:
                    propose(Change("create", name, None, floor.floor_id, f"Add area {name} on {floor.name}"))
                continue
            for match in matches:
                if match:
                    move("area", match.id, match.name, match.floor_id, floor.floor_id)
            for mark in room.get("layout", {}).get("marks", []):
                if "entity" not in mark or not (entity := entities.async_get(mark["entity"])):
                    continue
                if entity.id != mark["entity"] or entity.platform == "homescan":
                    continue
                if "device" in mark:
                    if entity.device_id != mark["device"] or not (device := devices.async_get(entity.device_id)):
                        continue
                    move("device", device.id, device.name_by_user or device.name or entity.entity_id, device.area_id, area.id)
                else:
                    device = devices.async_get(entity.device_id) if entity.device_id else None
                    if entity.area_id is None and device and device.area_id == area.id:
                        continue
                    move("entity", entity.id, entity.entity_id, entity.area_id, area.id)

    for target, previous in saved.get("moves", {}).items():
        kind, key = previous["kind"], previous["key"]
        old, new = previous["before"], previous["after"]
        if kind == "area":
            item = areas.async_get_area(key)
            lookup = floors.async_get_floor
        else:
            item = devices.async_get(key) if kind == "device" else entities.async_get(key)
            lookup = areas.async_get_area
        if not item or (item.floor_id if kind == "area" else item.area_id) != new:
            continue
        if old and not lookup(old):
            continue
        if target not in proposals:
            label = getattr(item, "entity_id", None) or getattr(item, "name_by_user", None) or item.name or key
            origin = lookup(old).name if old else "Unassigned"
            if current := lookup(new):
                propose(Change(kind, key, new, old, f"Put back {label}: {current.name} → {origin}", True))

    return {c.id: c for c in proposals.values() if c}


def review(hass, saved, selected):
    """No await between checking the old values and applying the selected lines."""
    changes = _changes(hass, saved)
    results = []
    if set(selected) - changes.keys():
        results.append("Home Assistant changed. Nothing sent. Review the updated list.")
    else:
        for key in dict.fromkeys(selected):
            line = changes[key]
            try:
                _apply(hass, line)
            except (ValueError, KeyError) as error:
                results.append(f"Failed: {line.title} ({error})")
                continue
            results.append(f"Done: {line.title}")
            if line.undo:
                saved["moves"].pop(line.target, None)
            elif line.kind in ("area", "device", "entity"):
                saved.setdefault("moves", {})[line.target] = asdict(line)
        if selected:
            changes = _changes(hass, saved)
    return {"results": results, "changes": [{"id": key, "title": line.title} for key, line in changes.items()]}


def _apply(hass, line):
    if line.kind == "floor":
        fr.async_get(hass).async_create(line.key, level=line.after)
    elif line.kind == "create":
        ar.async_get(hass).async_create(line.key, floor_id=line.after)
    elif line.kind == "area":
        ar.async_get(hass).async_update(line.key, floor_id=line.after)
    elif line.kind == "device":
        devices = dr.async_get(hass)
        if isinstance(devices.async_get(line.key), dr.ChildDeviceEntry):
            devices.async_update_child_device(line.key, area_id=line.after)
        else:
            devices.async_update_device(line.key, area_id=line.after)
    elif line.kind == "entity":
        entities = er.async_get(hass)
        entities.async_update_entity(entities.async_get(line.key).entity_id, area_id=line.after)
