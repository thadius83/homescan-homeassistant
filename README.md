# HomeScan for Home Assistant

HomeScan puts a scanned home in the Home Assistant sidebar. It works with the iPhone off. The page uses Home Assistant's light and dark themes and needs no extra cards.

- Each room has a device with floor area and volume. Each storey has a total floor area. Estimated sizes have an `estimated` attribute. A missing size and any total that needs it show as unknown.
- Select a floor or tap the stairs. Placed devices follow their live states. The plan shows current motion. An always-on device still contributes power without lighting the room.
- Tap a light, fan or play/pause control once. Switches and plugs normally need a second tap within four seconds. Choose one tap or show only on the phone. The viewer's own HA permissions apply.
- Power uses only the house load and plug readings chosen in the app. Choose W or kW sensors. Each reading counts once. Unavailable readings show as missing. The remainder includes any unreported plug loads.

<!-- ha-marketplace:exclude-start -->
## Install

HomeScan requires Home Assistant 2026.12 or later and a HomeScan iPhone build with **Files > Send plan**.

1. In **Settings > Marketplace**, select **Add from link** and connect GitHub if prompted.
2. Enter `https://github.com/thadius83/homescan-homeassistant` and select **Add**.
3. Open **HomeScan**, select **Install** and follow the setup prompts. The sidebar dashboard is included.

For a manual installation, copy `custom_components/homescan` into your configuration's `custom_components` directory and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Set up

1. As an administrator, add **HomeScan** under **Settings > Devices & services**.
2. Choose the ordinary HA user the phone signs in as. Only this user can send a plan. Use **Reconfigure** to change the pairing.
3. On the iPhone, enable **Show live devices** in Settings. Open the plan and choose **Files > Send plan**. Choose optional power sensors, set names and controls, then tap **Send plan**.
4. Open **HomeScan** in the sidebar. All signed-in household users can view the drawing. The app updates this plan while open and connected. Choose **Stop automatic updates** in Files to stop. Replacing another home needs confirmation.

The original room sensors follow rescans and renames. Names and assignments you set manually in HA are preserved. Removing a room from the plan removes its HomeScan sensors. Invalid and stale updates leave the saved drawing in place.

## Optional changes

An administrator can enable changes during setup or reconfiguration. The default is off. On the phone, choose **Review floors, areas and devices** after sending the plan. Select missing floors first, then areas and assignments as they become available. Nothing starts selected. If the selected lines are stale the app gets a refreshed list. Choose **Put back** to reverse a move while it still has the value HomeScan set. HomeScan never deletes or renames HA floors or areas, edits other dashboards or changes Energy settings.

## Data and removal

HA's private storage and its backups hold room names, measurements, plan geometry, device links, control and power choices, and previous assignments. Photos, raw scans, insurance records and absolute location stay on the phone. Removing the integration deletes its plan, sidebar, devices and sensors. Your floors, areas and device assignments stay.

## Tests

Use the matching `pytest-homeassistant` version and run `python -m pytest -q`. The WebSocket commands are `homescan/info`, `homescan/plan/save`, `homescan/plan/get` and `homescan/changes`. See `custom_components/homescan/plan.py` for the drawing format.

Open `tests/panel.html` locally and run `await checkPanel()` in the browser console. It exercises the actual panel with a simulated HA shell, icons and entity states.
