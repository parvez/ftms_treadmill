# FTMS Treadmill for Home Assistant

**Your treadmill's live data on your own dashboard. No phone, no app, no cloud.**

<picture>
  <source media="(prefers-color-scheme: light)" srcset="images/stats-light.png">
  <img alt="Treadmill Stats card with sample data" src="images/stats.png">
</picture>

Many treadmills send their data over the standard Bluetooth Fitness Machine Service (FTMS). This
integration reads it with your existing Home Assistant Bluetooth, and lets you walk a route on a map.

> **Early version.** Tested with simulated data, not yet on a real treadmill. If yours connects but
> shows nothing, please see [If it doesn't work](#if-it-doesnt-work).

**Read-only on purpose.** It never starts, stops or changes the speed of the belt.

## What you get

- **Live data:** speed, incline, distance, time, calories and heart rate. A reading your treadmill
  doesn't send shows as unknown. Distance and time are worked out from the speed if they're missing.
- **Total distance** over all your sessions, kept over restarts.
- **Belt moving** sensor, useful in automations.
- **Connection switch:** connect when you want, and free the treadmill for its own app when you're done.
- **Routes on a map:** pick a GPX file and a marker moves along it by the distance you cover, with lap
  progress. No real GPS is involved.
- **Miles or kilometers,** following your Home Assistant units.
- **Four dashboard cards:** Treadmill Card (map and stats), Stats, Controls and Graphs. They find your
  treadmill by themselves and follow your light or dark theme.

## Install

1. In HACS, open the three-dot menu, choose **Custom repositories**, add
   `https://github.com/parvez/ftms_treadmill` and pick the type **Integration**.
2. Download **FTMS Treadmill**, then restart Home Assistant.
3. Turn the treadmill on and close its phone app.
4. Go to **Settings → Devices & Services**. Your treadmill should show up as discovered. If not, choose
   **Add Integration → FTMS Treadmill**.
5. Turn on the **Connection** switch, then start the treadmill with its own controls.

To install by hand instead, copy `custom_components/ftms_treadmill` into your
`config/custom_components` folder and restart.

**You need** Home Assistant 2024.12 or newer, a Bluetooth adapter or ESPHome Bluetooth proxy in range,
and a treadmill that supports FTMS.

## Routes

Open **Settings → Devices & Services → FTMS Treadmill → Configure** to upload a GPX file, add one by
URL, remove one, or set where the built-in Home loop starts and its shape. Switch between routes with
the **Route** selector.

One full pass of the route is one lap. A route that ends away from its start is walked back again.

## If it doesn't work

- **Not found, or won't connect:** most treadmills accept one Bluetooth connection at a time. Close the
  phone app, and check the signal. A Bluetooth proxy near the treadmill helps.
- **Connected, but everything stays at 0:** start the belt first. If it still shows nothing, walk for a
  minute, then open the treadmill's device page, choose **Download diagnostics**, and attach the file to
  [an issue](https://github.com/parvez/ftms_treadmill/issues). It leaves out your treadmill's name and
  address, and your routes.

## Privacy

Everything runs on your Home Assistant. The only request to the internet is the GPX link, if you add a
route by URL. The Home loop starts at your home location unless you change it, so check the map before
sharing a screenshot.

## Disclaimer

Provided as-is, with no warranty. Always use the treadmill's own controls and safety key. Not affiliated
with any treadmill maker.
