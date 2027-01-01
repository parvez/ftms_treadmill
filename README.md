# FTMS Treadmill for Home Assistant

**Your treadmill's live data on your own dashboard — no phone, no treadmill app, no cloud.**

<picture>
  <source media="(prefers-color-scheme: light)" srcset="images/hero-light.png">
  <img alt="Treadmill Card: a walking route on a map with live speed, incline and lap progress" src="images/hero.png">
</picture>

Many treadmills already broadcast their workout over Bluetooth, using an open standard called the
Fitness Machine Service (FTMS). This Home Assistant integration listens to it over your existing
Bluetooth, turns everything the treadmill reports into native Home Assistant entities, and lets you
walk a real route on a map while you're at it — all on your network, nothing sent anywhere.

**Read‑only by design.** It never starts, stops or changes the speed of the belt. Your treadmill's own
controls stay in charge.

> Unofficial and not affiliated with any treadmill maker. Pictures on this page show sample data on a
> made‑up map.

---

## What you get

- **Live workout data** — speed, incline, distance this session, elapsed time, calories, heart rate,
  and total distance over all your sessions. A reading your treadmill doesn't send shows as unknown.
- **A Connection switch** — connect on demand and free the treadmill for other apps when you're done.
- **A virtual route on the map** — pick a GPX and a walker marker moves along it by the distance you
  cover, with the covered portion highlighted. No real GPS is involved; it's a visual.
- **The map follows you** — once you connect, the map keeps your marker in view. Drag it to look around,
  then tap **Follow me** to go back, or tap **Whole route** to see it all. To start with the whole route
  instead, add `follow: false` to the Treadmill Card.
- **Loop length and lap progress** — see which lap you're on and how far into it you are (for example,
  *Lap 2 · 0.86 of 1.20 mi*).
- **A Belt moving sensor** — start a fan, pause the vacuum or dim the lights when you start walking.
- **Miles or kilometers** — follows your Home Assistant units.
- **Light and dark** — the cards and the map follow your Home Assistant theme automatically.
- **Four drop‑in Lovelace cards**, all auto‑detecting your treadmill (no entity IDs to type).

### The cards

| | Dark | Light |
|---|---|---|
| **Treadmill Card** — map, live stats and lap progress, full‑screen friendly | ![Treadmill Card, dark](images/hero.png) | ![Treadmill Card, light](images/hero-light.png) |
| **Treadmill Stats** — the numbers at a glance | ![Stats, dark](images/stats.png) | ![Stats, light](images/stats-light.png) |
| **Treadmill Controls** — connect + switch routes | ![Controls, dark](images/controls.png) | ![Controls, light](images/controls-light.png) |
| **Treadmill Graphs** — speed/incline history and distance per day | *(built‑in graphs, auto‑wired)* | *(built‑in graphs, auto‑wired)* |

There is nothing to set for light or dark: the cards switch when your Home Assistant theme does.

---

## Routes

Open **Settings → Devices & Services → FTMS Treadmill → Configure**:

- **Upload a GPX file** right in the browser.
- **Add a route by URL** — paste a link to a `.gpx` (share routes with friends).
- **Switch** between stored routes with the Route selector (on the Controls card or as an entity).
- **Remove** routes you no longer want.
- **Home loop** — a generated fallback shape centred on a point you choose, in **heart** (default),
  **star**, **figure‑8**, or **oval**.

The marker advances by your true distance. At the end, a loop goes round again. A route that finishes
somewhere else is walked back to the start, then out again.

### Make your own route

You can draw a route for free at [bikerouter.de](https://bikerouter.de/), a separate website with no
ties to this project:

1. Open the site and move the map to where you want to walk.
2. Select the pencil (draw) tool, then click your start, a few places along the way, and your finish.
   The route follows real roads and paths between them.
3. For a loop, click your start point again at the end.
4. Select **Download**, set the format to **GPX** and the target device to **Generic**, then select
   **Start Download**.
5. In Home Assistant, go to **Settings → Devices & Services → FTMS Treadmill → Configure → Upload a GPX
   file** and pick the file. It becomes the active route.

A GPX from another app works too, as long as it contains a track or route.

### Laps

One full pass of the route is one lap. On a route that doesn't finish where it starts, walking there is
one lap and walking back is the next. Switching routes mid‑walk works the lap out again from your
distance this session.

---

## Install

### With HACS (recommended)

1. Open **HACS** in Home Assistant and search for **FTMS Treadmill**
   ([open it directly](https://my.home-assistant.io/redirect/hacs_repository/?owner=parvez&repository=ftms_treadmill&category=integration)).
   If the search doesn't find it, use the direct link.
2. Select **Download**, then restart Home Assistant.

HACS also tells you when an update is available.

### Manual copy

Copy the `custom_components/ftms_treadmill` folder into your Home Assistant `config/custom_components`
directory and restart Home Assistant.

### Add your treadmill

Turn the treadmill on and close its phone app, then go to **Settings → Devices & Services → Add
Integration → FTMS Treadmill**. It may also show up there by itself as a discovered device.

Turn on the **Connection** switch, then start the belt with the treadmill's own controls.

The dashboard cards register themselves — just **Add Card** and pick *Treadmill Card*, *Treadmill
Stats*, *Treadmill Controls*, or *Treadmill Graphs*.

**Requirements**

- Home Assistant 2024.12 or newer.
- A Bluetooth adapter reachable by Home Assistant (built‑in, USB, or an ESPHome Bluetooth proxy).
- A treadmill in range that supports FTMS. This is an early version, tested so far with simulated
  treadmill data, so reports from real treadmills are very welcome.

---

## If it doesn't work

- **Not found, or won't connect** — most treadmills accept one Bluetooth connection at a time, so close
  the phone app. If the signal is weak, a Bluetooth proxy near the treadmill helps.
- **Connected, but everything stays at 0** — start the belt first. If it still shows nothing, walk for a
  minute, open the treadmill's device page, choose **Download diagnostics**, and attach the file to
  [an issue](https://github.com/parvez/ftms_treadmill/issues). It leaves out your treadmill's name and
  address, and your routes.

---

## Privacy

Everything runs locally on your Home Assistant. The treadmill has no GPS, so no real location is
collected. The only thing this integration downloads is a GPX link, if you add a route by URL. The Home
loop is centred on your home unless you move it — keep that in mind before sharing a screenshot, the
same as any map card.

## Works alongside Echelon Bike

Got a bike too? [Echelon Bike](https://github.com/parvez/echelon_bike) brings the same cards and routes
to Echelon bikes, and the two can be installed together.

## Disclaimer

Provided as‑is, with no warranty. You are responsible for how you use it with your own equipment. Always
use the treadmill's own controls and safety key.
