# HomeScan for Home Assistant

Puts the rooms you scanned with the HomeScan iPhone app into Home Assistant.

- **Each room** is a device in its own area, with its floor area and volume.
- **Each storey** has a total floor area.

Estimated sizes have an `estimated` attribute. A size the app couldn't measure shows as unknown, and so does a total that includes it.

## Install
You need Home Assistant 2026.12 or later.

1. In **Settings > Marketplace**, choose **Add from link** and paste `https://github.com/GITHUB-OWNER/homescan-homeassistant`.
2. In **Settings > Devices & services**, add **HomeScan**. Only an admin can do this.
3. Pick the user the app signs in as. An ordinary user is enough.

Only that user can send a plan. To change the user, choose **Reconfigure** on the HomeScan entry.

## What happens when the plan changes
- **Renamed or scanned again:** the same device and sensors, with the new name and sizes. Names you gave them in Home Assistant stay.
- **Removed:** its device and sensors go too. If it comes back, they get their old names back.
- **Moved to another area by hand:** it stays where you put it.
- A plan that's damaged, too big or from another home is refused, and the last good one stays.

HomeScan never makes, renames or deletes your areas and floors.

## What it stores
Storey and room names, sizes and matching areas, in Home Assistant's own storage. That's part of your Home Assistant backups.
Removing HomeScan deletes the plan, its devices and its sensors. It doesn't contact anything on the internet.

## For developers
The app uses two WebSocket commands, `homescan/info` and `homescan/plan/save`. The layout of a plan is in
`custom_components/homescan/plan.py`. Run the tests with `pytest`, using the `pytest-homeassistant` release that matches your Home Assistant.
