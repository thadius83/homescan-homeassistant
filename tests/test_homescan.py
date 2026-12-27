"""The app's side of the conversation, against a test Home Assistant and a made-up home."""

import copy

import pytest
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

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
    send.client = client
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

def drawing():
    plan = copy.deepcopy(PLAN)
    layout = {
        "floors": [[[0, 0], [4, 0], [4, 4], [0, 4]]],
        "walls": [[[0, 0], [4, 0]]], "windows": [], "openings": [], "doors": [], "furniture": [],
        "stairs": [{"outline": [[0, 0], [1, 0], [1, 2], [0, 2]], "destination": "up"}],
        "marks": [{"at": [1, 2], "kind": "light", "control": "default", "always_on": False}],
    }
    plan["storeys"][0]["rooms"][0]["layout"] = layout
    plan["storeys"].append({"id": "up", "name": "Upstairs", "level": 1, "rooms": []})
    return plan, layout


async def ask(send, command="homescan/plan/get", **args):
    await send.client.send_json_auto_id({"type": command, **args})
    reply = await send.client.receive_json()
    return reply["result"] if reply["success"] else reply["error"]["code"]


async def test_panel_save_read_reload_and_remove(hass, send):
    from homeassistant.components.frontend import DATA_PANELS

    panel = hass.data[DATA_PANELS]["homescan"]
    assert not panel.require_admin
    assert await ask(send) is None
    assert (await ask(send, "homescan/info"))["dashboard"]
    plan, layout = drawing()
    entities = er.async_get(hass)
    light = entities.async_get_or_create("light", "test", "light1")
    layout["marks"][0].update(entity=light.id, device="private")
    assert (await send(plan, expected_revision=0))["revision"] == 1
    assert (await send(plan, expected_revision=1))["revision"] == 1
    assert hass.data[DATA_PANELS]["homescan"] is panel
    assert await send(plan, expected_revision=0) == "stale"
    entities.async_update_entity(light.entity_id, new_entity_id="light.renamed")
    await hass.config_entries.async_reload(send.entry.entry_id)
    hass.config_entries.async_update_entry(send.entry, data={"user_id": "other"})
    # The dashboard is for household users. Pairing is still required for changes.
    result = await ask(send)
    room = result["storeys"][0]["rooms"][0]
    mark = room["layout"]["marks"][0]
    assert mark["entity"] == "light.renamed" and "device" not in mark
    assert "areas" not in room and "moves" not in result
    assert room["layout"]["stairs"][0]["destination"] == "up"
    assert await send(plan) == "not_paired"
    await hass.config_entries.async_remove(send.entry.entry_id)
    assert "homescan" not in hass.data[DATA_PANELS]
    assert await ask(send) is None


async def test_bad_drawings_keep_the_last_good_revision(hass, send):
    plan, layout = drawing()
    assert (await send(plan))["revision"] == 1
    for change in ({"walls": [[[1, 0]]]}, {"windows": [[[True, 2], [1, 2]]]},
                   {"floors": [[["1", 1], [3, 4], [1, 3]]]}, {"furniture": [[]]},
                   {"stairs": [{**layout["stairs"][0], "destination": "ground"}]},
                   {"marks": [{**layout["marks"][0], "control": "unlock"}]},
                   {"marks": [{**layout["marks"][0], "meter": "same"}] * 2}):
        bad, bad_layout = drawing()
        bad_layout.update(change)
        assert await send(bad) == "bad_plan"
    assert (await send())["revision"] == 1


async def test_only_reviewed_changes_and_undo(hass, send):
    from homeassistant.helpers import floor_registry as fr

    floors, areas, entities = fr.async_get(hass), ar.async_get(hass), er.async_get(hass)
    plan, layout = drawing()
    light = entities.async_get_or_create("light", "test", "lamp")
    layout["marks"][0]["entity"] = light.id
    await send(plan)

    async def changes(*lines):
        return await ask(send, "homescan/changes", plan_id="home", revision=1, selected=list(lines))

    def select(result, text):
        return next(line["id"] for line in result["changes"] if text in line["title"])

    assert await changes() == "disabled"
    hass.config_entries.async_update_entry(send.entry, data={**send.entry.data, "allow_changes": True})
    first = await changes()
    assert not floors.async_get_floor_by_name("Ground")
    second = await changes(select(first, "Add floor Ground"))
    assert floors.async_get_floor_by_name("Ground").level == 0
    assert not floors.async_get_floor_by_name("Upstairs")
    assert not areas.async_get_area_by_name("Study")
    # HA changed between checking the line and tapping send. Apply none of the selection.
    areas.async_create("Study")
    stale = await changes(select(second, "Add area Study"), select(second, "Garage"))
    assert "Nothing sent" in stale["results"][0]
    assert areas.async_get_area("garage").floor_id is None
    third = await changes(select(second, "Garage"), select(second, "light."))
    assert areas.async_get_area("garage").floor_id == "ground"
    assert entities.async_get(light.entity_id).area_id == "garage"
    await hass.config_entries.async_reload(send.entry.entry_id)
    await changes(select(third, "Put back light."), select(third, "Put back Garage"))
    assert entities.async_get(light.entity_id).area_id is None
    assert areas.async_get_area("garage").floor_id is None
    hass.config_entries.async_update_entry(send.entry, data={"user_id": "other", "allow_changes": True})
    assert await changes() == "not_paired"

async def test_create_area_and_move_only_the_linked_device(hass, send):
    from homeassistant.helpers import floor_registry as fr

    fr.async_get(hass).async_create("Ground", level=0)
    devices = dr.async_get(hass)
    other = MockConfigEntry(domain="test")
    other.add_to_hass(hass)
    device = devices.async_get_or_create(config_entry_id=other.entry_id, identifiers={("test", "tv")}, name="TV")
    switch = er.async_get(hass).async_get_or_create("switch", "test", "tv", device_id=device.id)
    plan, layout = drawing()
    layout["marks"][0].update(entity=switch.id, device=device.id)
    await send(plan)
    hass.config_entries.async_update_entry(send.entry, data={**send.entry.data, "allow_changes": True})
    args = {"plan_id": "home", "revision": 1}
    first = await ask(send, "homescan/changes", selected=[], **args)
    selected = [c["id"] for c in first["changes"] if "Add area Study" in c["title"] or "TV:" in c["title"]]
    assert len(selected) == 2
    updated = await ask(send, "homescan/changes", selected=selected, **args)
    assert all(line.startswith("Done") for line in updated["results"])
    assert ar.async_get(hass).async_get_area("study").floor_id == "ground"
    assert devices.async_get(device.id).area_id == "garage"
    assert er.async_get(hass).async_get(switch.entity_id).area_id is None
    assert not fr.async_get(hass).async_get_floor("upstairs")
    # A placement in a second area cannot be resolved by moving the entire device.
    plan["storeys"][0]["rooms"][1]["layout"] = copy.deepcopy(layout)
    await send(plan)
    conflict = await ask(send, "homescan/changes", plan_id="home", revision=2, selected=[])
    assert all("TV:" not in c["title"] for c in conflict["changes"])


async def test_static_panel_contains_no_saved_data(hass, send, hass_client):
    plan, _ = drawing()
    plan["storeys"][0]["rooms"][0]["name"] = "Not in the JavaScript"
    await send(plan)
    client = await hass_client()
    response = await client.get("/homescan-panel.js")
    assert response.status == 200
    script = await response.text()
    assert 'customElements.define("homescan-panel"' in script
    assert "Not in the JavaScript" not in script
