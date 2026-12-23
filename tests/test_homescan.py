"""The app's side of the conversation, against a test Home Assistant and a made-up home."""

import copy

import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

GARAGE = {"id": "g", "name": "Garage", "floor_area": 36.0, "volume": 90.0, "estimated": False, "areas": []}
STUDY = {"id": "s", "name": "Study", "floor_area": 9.0, "volume": 21.6, "estimated": True, "areas": []}
PLAN = {"id": "home", "storeys": [{"id": "ground", "name": "Ground", "rooms": [GARAGE, STUDY]}]}


@pytest.fixture
async def send(hass, hass_ws_client, hass_admin_user):
    """Set HomeScan up for the signed-in user, and return a way to send commands."""
    ar.async_get(hass).async_create("Garage")
    entry = MockConfigEntry(domain="homescan", title="HomeScan", data={"user_id": hass_admin_user.id})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    client = await hass_ws_client(hass)

    async def send(plan=None, **more):
        command = {"type": "homescan/plan/save", "format": 1, "plan": plan, **more} if plan is not None else {"type": "homescan/info"}
        await client.send_json_auto_id(command)
        answer = await client.receive_json()
        await hass.async_block_till_done()
        return answer["result"]["plan"] if answer["success"] else answer["error"]["code"]

    send.entry = entry
    return send


def room_device(hass, room):
    """Return a room's device."""
    devices = dr.async_child_entries_for_config_entry(dr.async_get(hass), hass.config_entries.async_entries("homescan")[0].entry_id)
    return next((device for device in devices if ("homescan", f"room/{room}") in device.identifiers), None)


async def test_only_the_chosen_user_is_heard(hass, send) -> None:
    """Even an admin is refused unless they're the one chosen."""
    hass.config_entries.async_update_entry(send.entry, data={"user_id": "someone else"})
    assert await send() == "not_paired"
    assert await send(PLAN) == "not_paired"
    assert hass.states.get("sensor.garage_floor_area") is None


async def test_a_bad_plan_leaves_the_last_good_one(hass, send) -> None:
    """Nothing is lost until a new plan has passed every check."""
    assert (await send(PLAN))["revision"] == 1
    twin = copy.deepcopy(PLAN)
    twin["storeys"][0]["rooms"][1]["id"] = "g"
    negative = copy.deepcopy(PLAN)
    negative["storeys"][0]["rooms"][0]["floor_area"] = -1
    big = copy.deepcopy(PLAN)
    big["storeys"][0]["rooms"] = [{**GARAGE, "id": str(n)} for n in range(5000)]
    for bad in (twin, negative, big, {}, {**PLAN, "location": [0, 0]}):
        assert await send(bad) == "bad_plan"
    assert await send({"id": "another home", "storeys": []}) == "different_plan"
    assert await send(PLAN, format=2) == "wrong_format"
    assert (await send())["revision"] == 1
    assert hass.states.get("sensor.garage_floor_area").state == "36.0"
    assert hass.states.get("sensor.homescan_ground_floor_area").state == "45.0"


async def test_rooms_follow_the_plan_but_not_over_his_changes(hass, send) -> None:
    """Rename, rescan, move by hand, remove and bring back."""
    await send(PLAN)
    garage = room_device(hass, "g")
    assert garage.area_id == "garage"
    er.async_get(hass).async_update_entity("sensor.garage_floor_area", name="His name")

    changed = copy.deepcopy(PLAN)
    changed["storeys"][0]["rooms"][0].update(name="Workshop", floor_area=40.0)
    await send(changed)
    assert room_device(hass, "g").id == garage.id
    assert room_device(hass, "g").name == "Workshop"
    assert hass.states.get("sensor.garage_floor_area").state == "40.0"

    shed = ar.async_get(hass).async_create("Shed").id
    dr.async_get(hass).async_update_child_device(garage.id, area_id=shed)
    changed["storeys"][0]["rooms"][0].update(volume=95.0, areas=["garage"])
    await send(changed)
    assert room_device(hass, "g").area_id == shed

    await send({**PLAN, "storeys": [{**PLAN["storeys"][0], "rooms": [STUDY]}]})
    assert room_device(hass, "g") is None
    assert hass.states.get("sensor.garage_floor_area") is None
    await send(changed)
    assert er.async_get(hass).async_get("sensor.garage_floor_area").name == "His name"
    assert len(ar.async_get(hass).areas) == 2


async def test_removing_it_leaves_nothing_behind(hass, send, hass_storage) -> None:
    """The plan describes a home, so it goes too."""
    await send(PLAN)
    key = f"homescan.{send.entry.entry_id}"
    assert hass_storage[key]["data"]["plan"] == PLAN
    await hass.config_entries.async_remove(send.entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage
    assert not [entity for entity in er.async_get(hass).entities.values() if entity.platform == "homescan"]
    assert await send() == "not_paired"
