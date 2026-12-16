"""Live Vessels: MarineTraffic's free live map of the ships around the site's
turbines, shown in a box of its own beside the site's map."""

from aiohttp import web

from .core import respond
from .site_map import middle

MAP = (
    "https://www.marinetraffic.com/en/ais/embed/zoom:10/centery:{lat:.4f}/"
    "centerx:{lon:.4f}/maptype:1/shownames:true/mmsi:0/shipid:0/fleet:/fleet_id:/"
    "vtypes:/showmenu:/remember:false"
)


async def live_vessels(request: web.Request) -> web.Response:
    centre = middle()
    if centre is None:
        raise web.HTTPNotFound()
    lat, lon = centre
    return respond(
        request,
        "Live Vessels",
        "<h1>Live Vessels</h1>"
        "<p class='muted'>MarineTraffic's live map of the ships around the farm. "
        "Tap a ship for its name, speed and where it's heading.</p>"
        "<div class='card live-map'><iframe "
        f"src='{MAP.format(lat=lat, lon=lon)}' title='Live vessels from MarineTraffic' "
        "loading='lazy' referrerpolicy='no-referrer' "
        "sandbox='allow-scripts allow-same-origin allow-popups'></iframe></div>"
        "<p class='muted'>Needs signal. Positions come from MarineTraffic and can be a "
        "few minutes old.</p>",
        back=("", "Home"),
    )
