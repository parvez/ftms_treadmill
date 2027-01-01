/*
 * Dashboard cards for the FTMS Treadmill integration. The map shows the chosen
 * route and how far along it you have walked; the stats sit on top.
 *
 * Bundled by the integration; add from the card picker, or:
 *   type: custom:ftms-treadmill-card
 *   prefix: sensor.my_treadmill   # only needed with more than one treadmill
 *   name: Treadmill
 *   height: 460                   # card height in px, or e.g. "100vh" (optional)
 *   follow: false                 # don't follow your position by itself (optional)
 */

/* Shared helpers for all the cards. */
const FTMS_KM_PER_MILE = 1.609344;
const FTMS_FOLLOW_ZOOM = 16;   // street level; the person's own zoom replaces it

// Follow Home Assistant's theme: dark unless it says light.
function ftmsApplyTheme(card, hass) {
  const light = !!hass.themes && hass.themes.darkMode === false;
  card.toggleAttribute("tm-light", light);
  return light;
}

// Home Assistant reports miles or km depending on its unit system.
function ftmsState(hass, base, suffix) {
  return hass && hass.states[`sensor.${base}_${suffix}`];
}
function ftmsNum(hass, base, suffix) {
  const e = ftmsState(hass, base, suffix);
  const v = e ? parseFloat(e.state) : NaN;
  return isNaN(v) ? null : v;
}
function ftmsUnits(hass, base) {
  const e = ftmsState(hass, base, "speed");
  const metric = !!e && e.attributes.unit_of_measurement === "km/h";
  return metric ? { speed: "km/h", distance: "km" } : { speed: "mph", distance: "mi" };
}
function ftmsMiles(hass, base, suffix) {
  const e = ftmsState(hass, base, suffix), v = ftmsNum(hass, base, suffix) || 0;
  return e && e.attributes.unit_of_measurement === "km" ? v / FTMS_KM_PER_MILE : v;
}
// A distance in miles, shown in the units the person uses.
function ftmsDistance(hass, base, miles) {
  return ftmsUnits(hass, base).distance === "km" ? miles * FTMS_KM_PER_MILE : miles;
}
function ftmsFixed(value, digits) {
  return value == null ? "\u2013" : value.toFixed(digits);   // dash: not sent
}
// Minutes per mile or km. Blank when standing still.
function ftmsPace(hass, base) {
  const speed = ftmsNum(hass, base, "speed");
  return speed >= 0.3 ? ftmsFmtTime(3600 / speed) : "\u2013";
}
function ftmsFmtTime(sec) {
  sec = Math.max(0, Math.round(sec || 0));
  const h = Math.floor(sec / 3600), m = Math.floor(sec / 60) % 60;
  const s = String(sec % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

// Which lap `miles` falls on, and how far into it. Null when there is no route.
function ftmsLap(miles, total) {
  if (!(total > 0)) return null;
  const walked = Math.max(0, miles || 0);
  const finished = Math.floor(walked / total);
  return { lap: finished + 1, done: Math.max(0, walked - finished * total), total };
}

class TreadmillCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    this._pointers = this._pointers || new Set();   // fingers now on the map
    if (this._config.prefix) this._setBase(this._config.prefix.replace(/^sensor\./, ""));
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = this._template();
    // Card options are free text, so set them as text/style, never as HTML.
    this.shadowRoot.getElementById("name").textContent = this._config.name || "Treadmill";
    const h = this._config.height;
    // Number -> px; string like "100vh"/"100%"/"90vh" -> used as-is; default 460px.
    this.shadowRoot.getElementById("card").style.height =
      h == null ? "460px" : (typeof h === "number" ? `${h}px` : String(h));
    this._wire();
  }

  connectedCallback() {
    // Home Assistant's map starts over when the dashboard tab is reopened.
    if (!this._map) return;
    this._framed = false;
    this._drawWhenReady();
  }

  _setBase(base) {
    this._base = base;
    this._tracker = `device_tracker.${base}_walk_position`;
  }

  _autoDetectBase() {
    // One treadmill -> use it automatically (walk_position is unique to us).
    const bases = [...new Set(
      Object.keys(this._hass.states)
        .filter((e) => e.startsWith("device_tracker.") && e.endsWith("_walk_position"))
        .map((e) => e.slice("device_tracker.".length, -"_walk_position".length))
    )];
    if (bases.length === 1) this._setBase(bases[0]);
    return bases.length;
  }

  set hass(hass) {
    this._hass = hass;
    const light = ftmsApplyTheme(this, hass);
    if (light !== this._light) {
      this._light = light;
      this._recolorRoute();
    }
    if (!this._base) {
      const count = this._autoDetectBase();
      if (!this._base) {
        const bg = this.shadowRoot.getElementById("mapbg");
        if (bg) bg.innerHTML = `<div class="mapfail">${
          count > 1
            ? "More than one treadmill found \u2014 add <b>prefix:</b> to the card."
            : "Looking for your treadmill\u2026"
        }</div>`;
        return;
      }
    }
    this._ensureMap();
    this._followNewSession();
    if (this._map) {
      this._map.hass = hass;
      if (!this._drawRoute() && !this._drawnClean) this._applyPaths();
      this._updateCamera();
    }
    this._render();
  }

  getCardSize() { return 9; }

  async _ensureMap() {
    if (this._map || this._mapLoading || !this._hass) return;
    this._mapLoading = true;
    const bg = this.shadowRoot.getElementById("mapbg");
    try {
      if (!this._hass.states[this._tracker]) throw new Error(`entity ${this._tracker} not found`);
      if (!window.loadCardHelpers) throw new Error("loadCardHelpers unavailable");
      const helpers = await window.loadCardHelpers();
      // Creating a map card loads the <ha-map> element we use directly below.
      try { helpers.createCardElement({ type: "map", entities: [this._tracker] }); } catch (_) {}
      await Promise.race([
        customElements.whenDefined("ha-map"),
        new Promise((_, rej) => setTimeout(() => rej(new Error("ha-map not available")), 4000)),
      ]);
      const map = document.createElement("ha-map");
      map.hass = this._hass;
      map.entities = [this._tracker];
      map.autoFit = true;
      map.themeMode = "auto";   // follow Home Assistant's light/dark theme
      map.style.cssText = "position:absolute;inset:0;height:100%;width:100%;display:block;";
      this._map = map;
      this._applyPaths();
      this._watchGestures(map);
      if (bg) { bg.innerHTML = ""; bg.appendChild(map); }
      this._drawWhenReady();
    } catch (e) {
      if (bg) {
        bg.innerHTML = `<div class="mapfail">Map unavailable<br><small></small></div>`;
        bg.querySelector("small").textContent = String(e.message || e);
      }
      console.warn("ftms-treadmill-card:", e);
    }
    this._mapLoading = false;
  }

  _drawWhenReady() {
    // ha-map loads its map a moment after it is added to the page.
    [200, 600, 1500, 3000].forEach((t) => setTimeout(() => {
      this._drawRoute();
      this._updateCamera();
    }, t));
  }

  /* Camera: follow the position, or show the whole route. */

  _followNewSession() {
    // The switch, not the Bluetooth link, so a dropout doesn't undo a pause.
    const on = !!this._switchOn();
    if (on && !this._wasOn && this._config.follow !== false) this._setFollowing(true);
    this._wasOn = on;
  }

  _setFollowing(on) {
    this._following = on;
    this._framed = false;   // makes _updateCamera move the map now
    this._renderFollow();
  }

  _renderFollow() {
    this.shadowRoot.getElementById("follow-label").textContent =
      this._following ? "Whole route" : "Follow me";
  }

  _routePoints() {
    const rs = this._hass && this._hass.states[`sensor.${this._base}_route`];
    const pts = rs && rs.attributes && rs.attributes.points;
    return pts && pts.length > 1 ? pts : null;
  }

  _position() {
    const tr = this._hass && this._hass.states[this._tracker];
    const a = tr && tr.attributes;
    return a && a.latitude != null && a.longitude != null ? [a.latitude, a.longitude] : null;
  }

  _updateCamera() {
    const m = this._map;
    // Home Assistant 2026.10 replaced ha-map's Leaflet properties with setView().
    if (!m || !(m.leafletMap || typeof m.setView === "function")) return;
    if (!this.shadowRoot.getElementById("card").offsetHeight) return;   // not on screen yet
    // Never move the map under the person's fingers.
    if (this._pointers.size || Date.now() - (this._wheelAt || 0) < 600) return;

    if (this._following) {
      const pos = this._position();
      if (!pos) return;
      const last = this._followedPos;
      if (this._framed && last && last[0] === pos[0] && last[1] === pos[1]) return;
      this._moveToPosition(pos, !this._framed);
      this._followedPos = pos;
    } else {
      const pts = this._routePoints();
      if (!pts || (this._framed && this._framedPts === pts)) return;
      if (!this._showRoute(pts)) return;
      this._framedPts = pts;
    }
    this._framed = true;
    m.autoFit = false;   // we frame the map ourselves
  }

  _moveToPosition(pos, starting) {
    const m = this._map, lmap = m.leafletMap;
    if (!starting && Date.now() - this._movedAt > 1200) {
      // Keep the person's own zoom. Skipped mid-animation, when it isn't final.
      const view = lmap ? { zoom: lmap.getZoom() } : m.getView && m.getView();
      if (view) this._followZoom = view.zoom;
    }
    this._movedAt = Date.now();
    const zoom = this._followZoom || FTMS_FOLLOW_ZOOM;

    // Center the position in the part of the map the bars leave free.
    const r = this.shadowRoot, bar = r.querySelector(".topbar");
    const top = bar.offsetTop + bar.offsetHeight;
    const bottom = r.getElementById("card").clientHeight - r.querySelector(".sheet").offsetTop;
    if (lmap) {
      const spot = lmap.project(pos, zoom).add([0, (bottom - top) / 2]);
      lmap.setView(lmap.unproject(spot, zoom), zoom);
    } else if (starting || m.getView) {
      m.fitBounds([pos], { zoom, pad: 0, padding: { top, bottom } });
    } else {
      m.panTo(pos);   // 2026.10 can't report its zoom, so leave it alone
    }
  }

  _showRoute(pts) {
    const m = this._map;
    try {
      if (m.leafletMap) m.leafletMap.fitBounds(pts, { padding: [18, 18] });
      else m.fitBounds(pts, { zoom: 18, pad: 0, padding: { top: 18, right: 18, bottom: 18, left: 18 } });
      return true;
    } catch (e) { return false; }
  }

  _watchGestures(map) {
    // A one-finger (or mouse) drag means "let me look around", so stop
    // following. Zooming doesn't: the map keeps following at the new zoom.
    let start = null, fingers = 0, moved = false;
    const move = (e) => {
      if (start && Math.hypot(e.clientX - start.x, e.clientY - start.y) > 8) moved = true;
    };
    const end = (e) => {
      this._pointers.delete(e.pointerId);
      if (this._pointers.size) return;
      window.removeEventListener("pointermove", move, true);
      window.removeEventListener("pointerup", end, true);
      window.removeEventListener("pointercancel", end, true);
      if (moved && fingers === 1) this._pauseFollow();
    };
    map.addEventListener("pointerdown", (e) => {
      if (!this._pointers.size) {
        start = { x: e.clientX, y: e.clientY };
        fingers = 0;
        moved = false;
        window.addEventListener("pointermove", move, true);
        window.addEventListener("pointerup", end, true);
        window.addEventListener("pointercancel", end, true);
      }
      this._pointers.add(e.pointerId);
      fingers++;
    }, true);
    map.addEventListener("wheel", () => { this._wheelAt = Date.now(); }, { capture: true, passive: true });
    map.addEventListener("keydown", (e) => { if (/^Arrow/.test(e.key)) this._pauseFollow(); }, true);
  }

  _pauseFollow() {
    if (!this._following) return;
    this._following = false;
    this._framedPts = this._routePoints();   // stay where the person dragged to
    this._renderFollow();
  }

  _routeColors() {
    // Lime disappears on a light map, so light mode uses a deeper green.
    return this._light
      ? { line: "#3f7d00", faint: "rgba(63,125,0,0.4)", faintOpacity: 0.4 }
      : { line: "#b6ff3a", faint: "rgba(182,255,58,0.25)", faintOpacity: 0.28 };
  }

  _recolorRoute() {
    const c = this._routeColors();
    if (this._fullLine) this._fullLine.setStyle({ color: c.line, opacity: c.faintOpacity });
    if (this._coverLine) this._coverLine.setStyle({ color: c.line });
    this._lastM = -1;   // makes _applyPaths redraw in the new colors
  }

  _sessionMiles() { return ftmsMiles(this._hass, this._base, "distance_this_session"); }

  _lap() {
    const rs = this._hass && this._hass.states[`sensor.${this._base}_route`];
    return ftmsLap(this._sessionMiles(), rs && rs.attributes && Number(rs.attributes.total_miles));
  }

  _drawnMiles(drawnTotal) {
    // The drawn line has fewer points than the real route, so it is slightly
    // shorter. Scale by lap progress to keep it in step with the lap readout.
    const lap = this._lap();
    return lap ? (lap.done / lap.total) * drawnTotal : 0;
  }

  _coveredPoints(pts) {
    // The part of the route walked this lap, up to the position. When the route is
    // walked there and back, every second lap runs from the end to the start.
    const cum = this._routeCum, total = cum[cum.length - 1] || 1;
    const mi = this._drawnMiles(total), lap = this._lap();
    const route = this._hass.states[`sensor.${this._base}_route`];
    let covered;
    if (route.attributes.out_and_back && lap && lap.lap % 2 === 0) {
      let i = pts.length - 1;
      while (i > 0 && total - cum[i - 1] <= mi) i--;
      covered = pts.slice(i).reverse();
    } else {
      let i = 0;
      while (i < pts.length - 1 && cum[i + 1] <= mi) i++;
      covered = pts.slice(0, i + 1);
    }
    covered.push(this._position() || covered[covered.length - 1]);
    return covered;
  }

  _haversineMi(a, b) {
    const R = 3958.7613, r = Math.PI / 180;
    const la1 = a[0] * r, la2 = b[0] * r;
    const dLa = (b[0] - a[0]) * r, dLo = (b[1] - a[1]) * r;
    const h = Math.sin(dLa / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin(dLo / 2) ** 2;
    return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
  }

  _drawRoute() {
    // Draw the route as solid Leaflet polylines (no per-point dots).
    const m = this._map;
    const L = m && m.Leaflet;
    const lmap = m && m.leafletMap;
    if (!L || !lmap || !this._hass) return false;
    const rs = this._hass.states[`sensor.${this._base}_route`];
    const pts = rs && rs.attributes && rs.attributes.points;
    if (!pts || pts.length < 2) return false;

    if (this._lineMap !== lmap) {               // new map → the old lines went with it
      this._lineMap = lmap;
      this._fullLine = this._coverLine = null;
    }
    if (this._routePts !== pts) {               // route changed → rebuild
      this._routePts = pts;
      const cum = [0];
      for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + this._haversineMi(pts[i - 1], pts[i]));
      this._routeCum = cum;
      if (this._fullLine) { this._fullLine.remove(); this._fullLine = null; }
      if (this._coverLine) { this._coverLine.remove(); this._coverLine = null; }
    }
    if (!this._fullLine) {
      const c = this._routeColors();
      this._fullLine = L.polyline(pts, { color: c.line, opacity: c.faintOpacity, weight: 3, interactive: false }).addTo(lmap);
      this._coverLine = L.polyline([pts[0]], { color: c.line, opacity: 1, weight: 4, interactive: false }).addTo(lmap);
      m.paths = [];        // make sure no dotted path is shown
      this._drawnClean = true;
    }
    this._coverLine.setLatLngs(this._coveredPoints(pts));
    return true;
  }

  _applyPaths() {
    if (!this._map || !this._hass) return;
    const rs = this._hass.states[`sensor.${this._base}_route`];
    const pts = rs && rs.attributes && rs.attributes.points;
    if (!pts || pts.length < 2) return;

    // Cache cumulative distance along the route when it changes.
    if (this._routePts !== pts) {
      this._routePts = pts;
      const cum = [0];
      for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + this._haversineMi(pts[i - 1], pts[i]));
      this._routeCum = cum;
      this._lastM = -1;
    }
    const cum = this._routeCum;
    const total = cum[cum.length - 1] || 1;
    const m = this._drawnMiles(total);       // miles into the current lap
    if (Math.abs(m - (this._lastM ?? -1)) < 0.02 && this._map.paths) return;  // throttle
    this._lastM = m;

    const c = this._routeColors();
    const wrap = (arr) => arr.map((p) => ({ point: p }));  // ha-map wants {point:[lat,lon]}
    this._map.paths = [
      { points: wrap(pts), color: c.faint },   // whole route, faint
      { points: wrap(this._coveredPoints(pts)), color: c.line }, // walked, bright
    ];
  }

  _styleTrail() {
    // Thin the highlighted route line (inside ha-map's shadow DOM).
    const mr = this._map && this._map.shadowRoot;
    if (!mr || mr.getElementById("tm-trail")) return;
    const style = document.createElement("style");
    style.id = "tm-trail";
    style.textContent = "path.leaflet-interactive{stroke-width:3px !important;}";
    mr.appendChild(style);
  }

  _connected() {
    const e = this._hass && this._hass.states[`binary_sensor.${this._base}_connected`];
    return e && e.state === "on";
  }
  _switchOn() {
    const e = this._hass && this._hass.states[`switch.${this._base}_connection`];
    return e && e.state === "on";
  }
  _toggle() {
    if (this._hass) this._hass.callService("switch", "toggle", {
      entity_id: `switch.${this._base}_connection`,
    });
  }
  _wire() {
    this.shadowRoot.getElementById("status-chip").addEventListener("click", () => this._toggle());
    this.shadowRoot.getElementById("follow").addEventListener("click", () => {
      this._setFollowing(!this._following);
      this._updateCamera();
    });
    this._renderFollow();
  }
  _set(id, value, unit) {
    const el = this.shadowRoot.getElementById(id);
    if (!el) return;
    el.querySelector(".v").textContent = value;
    el.querySelector(".u").textContent = unit;
  }

  _render() {
    if (!this._hass) return;
    const r = this.shadowRoot;
    const connected = this._connected();
    const on = this._switchOn();
    const hass = this._hass, base = this._base, units = ftmsUnits(hass, base);
    const num = (s) => ftmsNum(hass, base, s);

    const incline = num("incline");
    const frac = Math.max(0, Math.min(1, (incline || 0) / 15));
    const C = 2 * Math.PI * 46;
    r.getElementById("ring").style.strokeDasharray = `${frac * C} ${C}`;
    r.getElementById("ring").style.opacity = frac ? 1 : 0;   // round caps show a dot at 0
    r.getElementById("ring-val").textContent = ftmsFixed(incline, 1);
    r.getElementById("speed").textContent = ftmsFixed(num("speed") || 0, 1);
    r.getElementById("speed-unit").textContent = units.speed;
    r.getElementById("time").textContent = ftmsFmtTime(num("elapsed_time"));

    const lap = this._lap();
    r.getElementById("lap").hidden = !lap;
    if (lap) {
      const show = (miles) => ftmsDistance(hass, base, miles).toFixed(2);
      r.getElementById("lap-num").textContent = `Lap ${lap.lap}`;
      r.getElementById("lap-miles").textContent = `${show(lap.done)} of ${show(lap.total)} ${units.distance}`;
      r.getElementById("lap-fill").style.width = `${Math.min(100, (lap.done / lap.total) * 100)}%`;
    }

    this._set("stat-pace", ftmsPace(hass, base), `/${units.distance}`);
    this._set("stat-dist", ftmsDistance(hass, base, this._sessionMiles()).toFixed(2), units.distance);
    this._set("stat-cals", ftmsFixed(num("calories"), 0), "kcal");
    this._set("stat-heart", ftmsFixed(num("heart_rate"), 0), "bpm");
    this._set("stat-total", ftmsDistance(hass, base, ftmsMiles(hass, base, "total_distance")).toFixed(1), units.distance);

    // The top-right chip is the connect control and the status, in one.
    let label, color, glow;
    if (!on) { label = "Connect"; color = "#8a907f"; glow = "none"; }
    else if (connected) { label = "Connected"; color = "var(--tm-accent)"; glow = "0 0 10px var(--tm-glow)"; }
    else { label = "Connecting\u2026"; color = "#f5c518"; glow = "none"; }
    const dot = r.getElementById("dot");
    dot.style.background = color;
    dot.style.boxShadow = glow;
    r.getElementById("status").textContent = label;
    r.getElementById("status-chip").classList.toggle("on", on);

    this._styleTrail();
  }

  _template() {
    const h = this._config && this._config.height;
    // Fullscreen (viewport-sized or explicit) -> square off the corners.
    const fullscreen = this._config.fullscreen === true || (typeof h === "string" && /vh|dvh|%/.test(h));
    const radiusCss = fullscreen ? "0" : "24px";
    const borderCss = fullscreen ? "none" : "1px solid var(--tm-edge)";
    const shadowCss = fullscreen ? "none" : "var(--tm-shadow)";
    return `
      <style>
        :host { --tm-green:#b6ff3a; --tm-green2:#7bdc00; display:block; height:100%;
          --tm-accent:#b6ff3a; --tm-text:#fff; --tm-muted:#cdd3c2; --tm-dim:#8a907f; --tm-bg:#0a0c08;
          --tm-pill:rgba(8,10,6,.58); --tm-pill-hover:rgba(8,10,6,.8); --tm-line:rgba(255,255,255,.1);
          --tm-chip:rgba(255,255,255,.07); --tm-track:rgba(255,255,255,.14);
          --tm-edge:rgba(182,255,58,.18); --tm-edge-on:rgba(182,255,58,.5);
          --tm-shadow:0 10px 30px rgba(0,0,0,.45); --tm-glow:rgba(182,255,58,.6);
          --tm-tint:rgba(182,255,58,.14);
          --tm-s1:rgba(8,10,6,.96); --tm-s2:rgba(8,10,6,.55); --tm-s3:rgba(8,10,6,0);
          --tm-f1:24%; --tm-f2:46%; }
        :host([tm-light]) {
          --tm-accent:#3f7d00; --tm-text:#15190f; --tm-muted:#4b5342; --tm-dim:#656d5b; --tm-bg:#f4f7ee;
          --tm-pill:rgba(255,255,255,.85); --tm-pill-hover:#fff; --tm-line:rgba(20,30,10,.14);
          --tm-chip:rgba(255,255,255,.75); --tm-track:rgba(20,30,10,.15);
          --tm-edge:rgba(63,125,0,.25); --tm-edge-on:rgba(63,125,0,.55);
          --tm-shadow:0 6px 20px rgba(20,30,10,.18); --tm-glow:transparent;
          --tm-tint:rgba(123,220,0,.12);
          --tm-s1:rgba(248,250,244,.98); --tm-s2:rgba(248,250,244,.86); --tm-s3:rgba(248,250,244,0);
          --tm-f1:30%; --tm-f2:56%; }
        #card {
          position: relative; overflow: hidden; border-radius: ${radiusCss};
          min-height: 360px;
          color: var(--tm-text); font-family: var(--paper-font-body1_-_font-family, sans-serif);
          box-shadow: ${shadowCss};
          border: ${borderCss};
          background: var(--tm-bg);
        }
        /* Background: real HA map */
        #mapbg {
          position: absolute; inset: 0; z-index: 0;
          --ha-card-border-radius: 0px; --ha-card-border-width: 0px;
          --ha-card-box-shadow: none; --ha-card-background: var(--tm-bg);
        }
        #mapbg > * { height: 100% !important; }
        #mapbg ha-card { border: 0 !important; height: 100% !important; }
        .mapfail { position:absolute; inset:0; display:grid; place-items:center; text-align:center;
          color:var(--tm-muted); font-size:14px; padding:20px; background:var(--tm-bg); }
        .mapfail small { color:var(--tm-dim); }
        /* Scrims for legibility + green tint */
        .scrim {
          position: absolute; inset: 0; z-index: 1; pointer-events: none;
          background:
            radial-gradient(120% 70% at 85% -10%, var(--tm-tint), transparent 55%),
            linear-gradient(to top, var(--tm-s1) 0%, var(--tm-s2) var(--tm-f1), var(--tm-s3) var(--tm-f2));
        }
        .topbar {
          position: absolute; top: 12px; left: 12px; right: 12px; z-index: 3;
          display: flex; align-items: center; justify-content: space-between;
        }
        .brand { display:flex; align-items:center; gap:9px; font-weight:700; letter-spacing:.3px;
          background: var(--tm-pill); backdrop-filter: blur(6px);
          padding: 7px 12px 7px 8px; border-radius: 999px; border:1px solid var(--tm-line); }
        .brand .logo { width:28px; height:28px; border-radius:9px;
          background:linear-gradient(135deg,var(--tm-green),var(--tm-green2));
          display:grid; place-items:center; color:#0a0c08; }
        .brand .logo svg { width:18px; height:18px; }
        .status { display:flex; align-items:center; gap:7px; font-size:12px; font-weight:600; color:var(--tm-text);
          background: var(--tm-pill); backdrop-filter: blur(6px); cursor:pointer; user-select:none;
          padding: 8px 14px; border-radius: 999px; border:1px solid var(--tm-line);
          transition: background .2s ease, border-color .2s ease; }
        .status:hover { background: var(--tm-pill-hover); border-color: var(--tm-edge-on); }
        .status.on { border-color: var(--tm-edge-on); }
        #dot { width:9px; height:9px; border-radius:50%; background:#666; }
        #follow { position:absolute; top:58px; right:12px; z-index:3; font:inherit;
          display:flex; align-items:center; gap:6px; font-size:12px; font-weight:600; color:var(--tm-text);
          background:var(--tm-pill); backdrop-filter:blur(6px); cursor:pointer;
          padding:8px 14px; border-radius:999px; border:1px solid var(--tm-line); }
        #follow:hover { background:var(--tm-pill-hover); border-color:var(--tm-edge-on); }
        /* Foreground sheet */
        .sheet { position: absolute; left:0; right:0; bottom:0; z-index: 3; padding: 14px 16px 16px; }
        .hero { display:flex; align-items:center; gap:16px; margin-bottom: 12px; }
        .ring-wrap { position:relative; width:104px; height:104px; flex:0 0 auto; }
        .ring-wrap svg { display:block; width:100%; height:100%; transform:rotate(-90deg); }
        .ring-bg { fill:none; stroke:var(--tm-track); stroke-width:9; }
        #ring { fill:none; stroke:var(--tm-accent); stroke-width:9; stroke-linecap:round;
          transition:stroke-dasharray .4s ease; filter:drop-shadow(0 0 6px var(--tm-glow)); }
        .ring-center { position:absolute; inset:0; display:grid; place-items:center; text-align:center; }
        #ring-val { font-size:26px; font-weight:800; line-height:1; }
        .ring-center small { color:var(--tm-muted); font-size:9px; letter-spacing:.5px; }
        .speed { flex:1; min-width:0; }
        .speed .big { font-size: clamp(38px, 12vw, 54px); font-weight:800; line-height:.95; }
        .speed .big .unit { font-size:18px; color:var(--tm-accent); margin-left:6px; }
        .speed .sub { color:var(--tm-muted); font-size:13px; margin-top:4px; }
        .speed .sub b { color:var(--tm-text); }
        .lap-bar { height:5px; max-width:260px; margin-top:6px; border-radius:999px;
          background:var(--tm-track); overflow:hidden; }
        #lap-fill { height:100%; width:0; border-radius:999px; background:var(--tm-accent);
          transition:width .4s ease; }
        .chips { display:grid; grid-template-columns:repeat(5,1fr); gap:8px; }
        .chip { background:var(--tm-chip); border:1px solid var(--tm-line);
          border-radius:14px; padding:9px 6px; text-align:center; backdrop-filter: blur(3px); min-width:0; }
        .chip .label { color:var(--tm-muted); font-size:10px; text-transform:uppercase; letter-spacing:.4px;
          white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
        .chip .v { font-size: clamp(15px, 4.6vw, 20px); font-weight:800; }
        .chip .u { font-size:11px; color:var(--tm-muted); margin-left:2px; font-weight:500; }
        @media (max-width: 420px) {
          .chips { grid-template-columns:repeat(3,1fr); }
          .ring-wrap { width:88px; height:88px; }
          .foot .hint { display:none; }
        }
      </style>
      <div id="card">
        <div id="mapbg"></div>
        <div class="scrim"></div>
        <div class="topbar">
          <div class="brand">
            <span class="logo">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
                   stroke-linecap="round" stroke-linejoin="round">
                <circle cx="11" cy="4" r="1.6"/><path d="M11 8 L10 13 L13 16 L12.5 19"/>
                <path d="M10 13 L6.5 18"/><path d="M7.5 11 L11 8 L14.5 11"/><path d="M4 21.5 H17 L20 7 H17.5"/>
              </svg>
            </span>
            <span id="name"></span>
          </div>
          <div class="status" id="status-chip"><span id="dot"></span><span id="status">Connect</span></div>
        </div>
        <button id="follow" type="button"><span id="follow-label"></span></button>
        <div class="sheet">
          <div class="hero">
            <div class="ring-wrap">
              <svg width="104" height="104" viewBox="0 0 104 104">
                <circle class="ring-bg" cx="52" cy="52" r="46"/>
                <circle id="ring" cx="52" cy="52" r="46" stroke-dasharray="0 400"/>
              </svg>
              <div class="ring-center"><div><div id="ring-val">0</div><small>INCLINE %</small></div></div>
            </div>
            <div class="speed">
              <div class="big"><span id="speed">0.0</span><span class="unit" id="speed-unit">mph</span></div>
              <div class="sub">Elapsed <b id="time">0:00</b></div>
              <div id="lap" hidden>
                <div class="sub"><b id="lap-num">Lap 1</b> \u00b7 <span id="lap-miles"></span></div>
                <div class="lap-bar"><div id="lap-fill"></div></div>
              </div>
            </div>
          </div>
          <div class="chips">
            <div class="chip" id="stat-pace"><div class="label">Pace</div><div><span class="v">0</span><span class="u"></span></div></div>
            <div class="chip" id="stat-dist"><div class="label">Distance</div><div><span class="v">0</span><span class="u"></span></div></div>
            <div class="chip" id="stat-cals"><div class="label">Calories</div><div><span class="v">0</span><span class="u"></span></div></div>
            <div class="chip" id="stat-heart"><div class="label">Heart</div><div><span class="v">0</span><span class="u"></span></div></div>
            <div class="chip" id="stat-total"><div class="label">Total</div><div><span class="v">0</span><span class="u"></span></div></div>
          </div>
        </div>
      </div>`;
  }
}

customElements.define("ftms-treadmill-card", TreadmillCard);

/* Helpers and colors for the simpler cards below. */
const FTMS_COLORS = `
        :host { --g:#b6ff3a; --bg:linear-gradient(160deg,#10140c,#0a0c08); --edge:rgba(182,255,58,.15);
          --text:#fff; --muted:#9aa08f; --tile:rgba(255,255,255,.05); --line:rgba(255,255,255,.09);
          --field:#1a1f14; --btn:#2a2f22; --btn-text:#cfe8a0; color-scheme:dark; }
        :host([tm-light]) { --g:#3f7d00; --bg:linear-gradient(160deg,#fff,#f4f7ee); --edge:rgba(63,125,0,.25);
          --text:#15190f; --muted:#59614f; --tile:rgba(63,125,0,.06); --line:rgba(20,30,10,.12);
          --field:#fff; --btn:#e3ebd6; --btn-text:#2f5c00; color-scheme:light; }`;
function ftmsDetectBase(states) {
  const bases = [...new Set(
    Object.keys(states)
      .filter((e) => e.startsWith("device_tracker.") && e.endsWith("_walk_position"))
      .map((e) => e.slice("device_tracker.".length, -"_walk_position".length))
  )];
  return bases.length === 1 ? bases[0] : null;
}
/* ---- Stats: chips, no map ---- */
class TreadmillStatsCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    if (this._config.prefix) this._base = this._config.prefix.replace(/^sensor\./, "");
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = this._tpl();
  }
  set hass(hass) {
    this._hass = hass;
    ftmsApplyTheme(this, hass);
    if (!this._base) this._base = ftmsDetectBase(hass.states);
    if (!this._base) return;
    this._render();
  }
  getCardSize() { return 4; }
  _render() {
    const r = this.shadowRoot, hass = this._hass, base = this._base;
    const units = ftmsUnits(hass, base), num = (s) => ftmsNum(hass, base, s);
    const far = (s, digits) => ftmsDistance(hass, base, ftmsMiles(hass, base, s)).toFixed(digits);
    const set = (id, value, unit) => {
      r.getElementById(id).textContent = value;
      r.getElementById(`${id}-unit`).textContent = unit;
    };
    set("speed", ftmsFixed(num("speed") || 0, 1), units.speed);
    set("incline", ftmsFixed(num("incline"), 1), "%");
    set("pace", ftmsPace(hass, base), `/${units.distance}`);
    set("distance", far("distance_this_session", 2), units.distance);
    set("time", ftmsFmtTime(num("elapsed_time")), "");
    set("calories", ftmsFixed(num("calories"), 0), "kcal");
    set("heart", ftmsFixed(num("heart_rate"), 0), "bpm");
    set("total", far("total_distance", 1), units.distance);
  }
  _chip(id, label) {
    return `<div class="chip"><div class="l">${label}</div><div class="v"><span id="${id}">0</span><small id="${id}-unit"></small></div></div>`;
  }
  _tpl() {
    return `
      <style>
        ${FTMS_COLORS}
        .wrap { border-radius:18px; padding:14px; color:var(--text);
          font-family:var(--paper-font-body1_-_font-family,sans-serif);
          background:var(--bg); border:1px solid var(--edge); }
        .grid { display:grid; grid-template-columns:repeat(4,1fr); gap:10px; }
        .chip { background:var(--tile); border:1px solid var(--line);
          border-radius:14px; padding:12px; text-align:center; }
        .l { color:var(--muted); font-size:11px; text-transform:uppercase; letter-spacing:.5px; }
        .v { font-size:24px; font-weight:800; margin-top:3px; }
        .v small { font-size:12px; color:var(--muted); margin-left:3px; font-weight:500; }
        @media (max-width:480px){ .grid { grid-template-columns:repeat(2,1fr); } }
      </style>
      <div class="wrap"><div class="grid">
        ${this._chip("speed", "Speed")}
        ${this._chip("incline", "Incline")}
        ${this._chip("pace", "Pace")}
        ${this._chip("distance", "Distance")}
        ${this._chip("time", "Time")}
        ${this._chip("calories", "Calories")}
        ${this._chip("heart", "Heart")}
        ${this._chip("total", "Total")}
      </div></div>`;
  }
}
customElements.define("ftms-treadmill-stats-card", TreadmillStatsCard);

/* ---- Controls: connect toggle + route switcher ---- */
class TreadmillControlsCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    if (this._config.prefix) this._base = this._config.prefix.replace(/^sensor\./, "");
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = this._tpl();
    this._wire();
  }
  set hass(hass) {
    this._hass = hass;
    ftmsApplyTheme(this, hass);
    if (!this._base) this._base = ftmsDetectBase(hass.states);
    if (!this._base) return;
    this._render();
  }
  getCardSize() { return 2; }
  _state(entity) { return this._hass.states[entity]; }
  _wire() {
    const r = this.shadowRoot;
    r.getElementById("toggle").addEventListener("click", () => {
      if (this._base) this._hass.callService("switch", "toggle", {
        entity_id: `switch.${this._base}_connection`,
      });
    });
    r.getElementById("route").addEventListener("change", (e) => {
      if (this._base) this._hass.callService("select", "select_option", {
        entity_id: `select.${this._base}_route`, option: e.target.value,
      });
    });
  }
  _render() {
    const r = this.shadowRoot;
    const sw = this._state(`switch.${this._base}_connection`);
    const conn = this._state(`binary_sensor.${this._base}_connected`);
    const on = sw && sw.state === "on";
    const connected = conn && conn.state === "on";
    let color = "#8a907f", glow = "none", text = "Offline";
    if (on && connected) { color = "var(--g)"; glow = "0 0 10px var(--g)"; text = "Connected"; }
    else if (on) { color = "#f5c518"; text = "Connecting\u2026"; }
    const dot = r.getElementById("dot");
    dot.style.background = color; dot.style.boxShadow = glow;
    r.getElementById("status").textContent = text;
    const btn = r.getElementById("toggle");
    btn.classList.toggle("on", on); btn.textContent = on ? "Disconnect" : "Connect";

    const sel = this._state(`select.${this._base}_route`);
    const opts = (sel && sel.attributes && sel.attributes.options) || [];
    const el = r.getElementById("route");
    const sig = JSON.stringify(opts);
    if (el._sig !== sig) {
      el._sig = sig;
      // Route names are free text, so build the options as text, never as HTML.
      el.replaceChildren(...opts.map((o) => {
        const opt = document.createElement("option");
        opt.value = o;
        opt.textContent = o;
        return opt;
      }));
    }
    if (sel) el.value = sel.state;
    el.disabled = !sel;
  }
  _tpl() {
    return `
      <style>
        ${FTMS_COLORS}
        .wrap { border-radius:18px; padding:16px; color:var(--text); display:flex; flex-direction:column; gap:14px;
          font-family:var(--paper-font-body1_-_font-family,sans-serif);
          background:var(--bg); border:1px solid var(--edge); }
        .row { display:flex; align-items:center; justify-content:space-between; gap:12px; }
        .status { display:flex; align-items:center; gap:8px; font-weight:600; }
        #dot { width:10px; height:10px; border-radius:50%; background:#666; }
        #toggle { border:none; cursor:pointer; border-radius:999px; padding:12px 22px; font-weight:700;
          font-size:14px; background:var(--btn); color:var(--btn-text); transition:all .2s ease; }
        #toggle.on { background:linear-gradient(135deg,#b6ff3a,#7bdc00); color:#0a0c08;
          box-shadow:0 6px 18px rgba(182,255,58,.35); }
        label { color:var(--muted); font-size:11px; text-transform:uppercase; letter-spacing:.5px; display:block; margin-bottom:6px; }
        select { width:100%; box-sizing:border-box; background:var(--field); color:var(--text);
          border:1px solid var(--line); border-radius:12px; padding:12px; font-size:14px; }
      </style>
      <div class="wrap">
        <div class="row">
          <div class="status"><span id="dot"></span><span id="status">Offline</span></div>
          <button id="toggle">Connect</button>
        </div>
        <div><label>Route</label><select id="route"></select></div>
      </div>`;
  }
}
customElements.define("ftms-treadmill-controls-card", TreadmillControlsCard);

/* ---- Graphs: speed/incline history + distance per day ---- */
class TreadmillGraphsCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    if (this._config.prefix) this._base = this._config.prefix.replace(/^sensor\./, "");
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>#root>*{margin-bottom:12px;display:block;}</style><div id="root"></div>`;
  }
  set hass(hass) {
    this._hass = hass;
    if (!this._base) this._base = ftmsDetectBase(hass.states);
    if (!this._base) return;
    this._ensure();
    if (this._cards) this._cards.forEach((c) => (c.hass = hass));
  }
  getCardSize() { return 8; }
  async _ensure() {
    if (this._cards || this._loading || !window.loadCardHelpers) return;
    this._loading = true;
    try {
      const helpers = await window.loadCardHelpers();
      const hours = this._config.hours_to_show ?? 1;
      const hist = helpers.createCardElement({
        type: "history-graph", title: "This session", hours_to_show: hours,
        entities: [`sensor.${this._base}_speed`, `sensor.${this._base}_incline`],
      });
      const stat = helpers.createCardElement({
        type: "statistics-graph", title: "Distance per day", chart_type: "bar",
        period: "day", stat_types: ["change"],
        entities: [`sensor.${this._base}_total_distance`],
      });
      this._cards = [hist, stat];
      this._cards.forEach((c) => (c.hass = this._hass));
      const root = this.shadowRoot.getElementById("root");
      root.innerHTML = "";
      this._cards.forEach((c) => root.appendChild(c));
    } catch (e) { /* graphs unavailable */ }
    this._loading = false;
  }
}
customElements.define("ftms-treadmill-graphs-card", TreadmillGraphsCard);

window.customCards = window.customCards || [];
window.customCards.push(
  { type: "ftms-treadmill-card", name: "Treadmill Card", description: "Your route on a map with live treadmill stats" },
  { type: "ftms-treadmill-stats-card", name: "Treadmill Stats", description: "Live treadmill numbers" },
  { type: "ftms-treadmill-controls-card", name: "Treadmill Controls", description: "Bluetooth connection and route switcher" },
  { type: "ftms-treadmill-graphs-card", name: "Treadmill Graphs", description: "Speed and incline history, and distance per day" }
);
