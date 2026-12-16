"""The site map: a zoomable chart of every turbine and substation over
OpenStreetMap and, when switched on, other offshore wind farms around the UK and
Europe from EMODnet."""

import html
import json

from aiohttp import web

from . import windfarms
from .settings import SETTINGS
from .store import DATA

SCRIPT = r"""(function () {
  const box = document.getElementById("site-map");
  if (!box || !window.L) return;
  const d = JSON.parse(box.dataset.map);
  const LABEL_ZOOM = 13;
  const FARM_LABEL_ZOOM = 8;
  const css = getComputedStyle(document.documentElement);
  const c = (name) => css.getPropertyValue(name).trim();
  const map = L.map(box, {
    preferCanvas: true,
    zoomSnap: 0.5,
    scrollWheelZoom: false,
  });
  map.on("click focus", () => map.scrollWheelZoom.enable());
  box.addEventListener("mouseleave", () => map.scrollWheelZoom.disable());
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    referrerPolicy: "strict-origin",
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);
  map.createPane("farms").style.zIndex = 380;
  const farms = L.layerGroup();
  let farmsLoaded = false;
  const loadFarms = () => {
    if (farmsLoaded) return;
    farmsLoaded = true;
    fetch(d.home + "windfarms.json")
      .then((r) => r.json())
      .then((list) =>
        list.forEach((farm) => {
          const shape = L.polygon(farm.rings, {
            pane: "farms",
            color: c("--muted"),
            weight: 1.5,
            dashArray: "5 5",
            fillOpacity: 0.05,
          }).addTo(farms);
          const facts = [
            farm.status === "Construction" ? "Being built" : "Operating",
            farm.mw ? farm.mw + " MW" : "",
            farm.turbines ? farm.turbines + " turbines" : "",
          ].filter(Boolean);
          const card = document.createElement("div");
          const title = document.createElement("b");
          title.textContent = farm.name || "Wind farm";
          card.append(title, document.createElement("br"), facts.join(" · "));
          shape.bindPopup(card);
          if (farm.name && !farm.own)
            L.tooltip({
              permanent: true,
              direction: "center",
              className: "farm-label",
            })
              .setLatLng(shape.getBounds().getCenter())
              .setContent(farm.name)
              .addTo(farms);
        })
      )
      .catch(() => {
        farmsLoaded = false;
      });
  };
  const layers = {
    farms: farms,
    cables: L.layerGroup([
      ...d.corridors.map((corridor) =>
        L.polygon(corridor.rings, {
          pane: "farms",
          interactive: false,
          color: c("--warn"),
          weight: 0.5,
          opacity: 0.6,
          fillOpacity: 0.15,
        })
      ),
      ...d.cables.map((cable) =>
        L.polyline(cable.line, {
          pane: "farms",
          interactive: false,
          color: c("--warn"),
          opacity: cable.export ? 0.9 : 0.7,
          weight: cable.export ? 3 : 1.5,
        })
      ),
    ]),
  };
  document.querySelectorAll("[data-layer]").forEach((button) => {
    const name = button.dataset.layer;
    const show = (on) => {
      button.setAttribute("aria-pressed", on ? "true" : "false");
      if (on) {
        if (name === "farms") loadFarms();
        layers[name].addTo(map);
      } else layers[name].remove();
    };
    let saved = null;
    try {
      saved = localStorage.getItem("map-layer-" + name);
    } catch (e) {}
    show(saved === "1" || (!saved && button.dataset.default === "on"));
    button.addEventListener("click", () => {
      const on = button.getAttribute("aria-pressed") !== "true";
      show(on);
      try {
        localStorage.setItem("map-layer-" + name, on ? "1" : "0");
      } catch (e) {}
    });
  });
  const fill = { wtg: c("--muted"), tidal: c("--accent-fg"), oss: c("--text") };
  let here = null;
  d.points.forEach(([name, lat, lon, kind, selected]) => {
    const dot = L.circleMarker([lat, lon], {
      radius: selected ? 9 : kind === "oss" ? 7 : 5,
      weight: selected ? 3 : 1,
      color: selected ? c("--danger") : c("--card"),
      fillColor: selected ? c("--danger") : fill[kind],
      fillOpacity: 1,
    }).addTo(map);
    dot.bindTooltip(name, {
      permanent: true,
      direction: "top",
      offset: [0, -4],
      className: selected ? "wtg-label here" : "wtg-label",
    });
    dot.on("click", () => {
      location.href = d.home + "wtg?q=" + encodeURIComponent(name);
    });
    if (selected) here = [lat, lon];
  });
  const labels = () => {
    box.classList.toggle("far", map.getZoom() < LABEL_ZOOM);
    box.classList.toggle("wide", map.getZoom() < FARM_LABEL_ZOOM);
  };
  map.on("zoomend", labels);
  map.fitBounds(d.points.map((p) => [p[1], p[2]]), { padding: [16, 16] });
  if (here) map.setView(here, Math.max(map.getZoom(), 12));
  labels();
})();"""


def middle() -> tuple[float, float] | None:
    """The middle of the turbines that have a position, or None."""
    placed = [
        (i["latitude"], i["longitude"])
        for i in DATA.turbines.values()
        if i.get("latitude") is not None and i.get("longitude") is not None
    ]
    if not placed:
        return None
    return (
        sum(p[0] for p in placed) / len(placed),
        sum(p[1] for p in placed) / len(placed),
    )


async def windfarms_file(request: web.Request) -> web.Response:
    """Other offshore wind farms for the map, marking the one the site's turbines
    are in so the map doesn't label it twice."""
    centre = middle() or (999.0, 999.0)
    return web.json_response(
        [
            {
                **farm,
                "own": any(
                    min(p[0] for p in ring) <= centre[0] <= max(p[0] for p in ring)
                    and min(p[1] for p in ring) <= centre[1] <= max(p[1] for p in ring)
                    for ring in farm["rings"]
                ),
            }
            for farm in windfarms.get_windfarms()
        ],
        headers={"Cache-Control": "private, max-age=86400"},
    )


async def site_map(home: str, selected: str | None) -> str:
    """The map's HTML, or nothing when no turbine has a position."""
    placed = {
        name: i
        for name, i in DATA.turbines.items()
        if i.get("latitude") is not None and i.get("longitude") is not None
    }
    if not placed:
        return ""
    points = []
    for name, info in placed.items():
        short = name[len(SETTINGS.wtg_prefix) :]
        points.append(
            [
                short,
                info["latitude"],
                info["longitude"],
                "oss"
                if short.upper().startswith("OSS")
                else "tidal"
                if info.get("bank_height") is not None
                else "wtg",
                name == selected,
            ]
        )
    farms = windfarms.get_windfarms()
    cables = DATA.map_layers.get("cables", (0.0, []))[1]
    corridors = DATA.map_layers.get("corridors", (0.0, []))[1]
    data = json.dumps(
        {"home": home, "points": points, "cables": cables, "corridors": corridors}
    )
    return (
        f"<link rel='stylesheet' href='{home}leaflet.css'>"
        "<figure class='site-map'>"
        f"<div id='site-map' data-map='{html.escape(data)}' role='application' "
        "aria-label='Site map: drag to move, pinch or scroll to zoom'></div>"
        "<div class='layers'>"
        + (
            "<button type='button' class='chip' data-layer='cables' "
            "data-default='on' aria-pressed='false'>Cables</button>"
            if cables or corridors
            else ""
        )
        + (
            "<button type='button' class='chip' data-layer='farms' "
            "aria-pressed='false'>Other Wind Farms</button>"
            if farms
            else ""
        )
        + "</div><figcaption>"
        + "".join(
            f"<span><i class='swatch {kind}'></i>{label}</span>"
            for kind, label in (
                ("wtg", "Turbine"),
                ("tidal", "Tidal"),
                ("oss", "Substation"),
                ("here", "Selected"),
            )
            if kind != "here" or selected in placed
        )
        + ("<span><i class='swatch cable'></i>Cable</span>" if cables else "")
        + (
            "<span><i class='swatch corridor'></i>Export cable corridor</span>"
            if corridors
            else ""
        )
        + (
            "<span class='source'>Cable routes are approximate: not for anchoring "
            "or digging."
            + (
                " Export corridor: contains data © The Crown Estate."
                if corridors
                else ""
            )
            + "</span>"
            if cables or corridors
            else ""
        )
        + (
            "<span class='source'>Other wind farms: EMODnet Human Activities.</span>"
            if farms
            else ""
        )
        + "</figcaption></figure>"
        f"<script src='{home}leaflet.js'></script><script>{SCRIPT}</script>"
    )
