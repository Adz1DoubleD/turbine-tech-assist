"""The line icons used across the website: SVG is the frame, PATHS the drawings."""

SVG = (
    "<svg width='{size}' height='{size}' viewBox='0 0 24 24' fill='none' "
    "stroke='currentColor' stroke-width='{width}' stroke-linecap='round' "
    "stroke-linejoin='round' aria-hidden='true'{extra}><path d='{d}'/></svg>"
)

PATHS = {
    "turbine": "M12 8.4V2.5 M13.4 10.8l5.2 3 M10.6 10.8l-5.2 3 M12 11.6V22 M9 22h6 "
    "M10.4 10a1.6 1.6 0 103.2 0 1.6 1.6 0 10-3.2 0",
    "home": "M3 11l9-7 9 7 M5 10v10h14V10",
    "plus": "M12 5v14 M5 12h14",
    "people": "M9 4a3.5 3.5 0 100 7 3.5 3.5 0 100-7z M2.5 20a6.5 6.5 0 0113 0 "
    "M16 4.5a3 3 0 010 6 M18 14a5.5 5.5 0 013.5 6",
    "search": "M11 4a7 7 0 100 14 7 7 0 100-14z M20 20l-3.5-3.5",
    "code": "M12 3l9 16H3z M12 10v4 M12 17h.01",
    "part": "M21 8l-9-5-9 5 9 5z M3 8v8l9 5 9-5V8 M12 13v8",
    "list": "M9 6h11 M9 12h11 M9 18h11 M4 6h.01 M4 12h.01 M4 18h.01",
    "board": "M6 4h12a2 2 0 012 2v12a2 2 0 01-2 2H6a2 2 0 01-2-2V6a2 2 0 012-2z "
    "M9 4v16 M13 9h4 M13 13h4",
    "wtg": "M12 7.6V3 M13.2 9.7l4 2.3 M10.8 9.7l-4 2.3 M12 10.4V21 "
    "M10.6 9a1.4 1.4 0 102.8 0 1.4 1.4 0 10-2.8 0",
    "weather": "M7 18a4 4 0 010-8 5 5 0 019.6-1.5A3.5 3.5 0 1117 18z",
    "install": "M12 3v12 M7 10l5 5 5-5 M5 21h14",
    "ship": "M2 20c2 1 4 1 6 0s4-1 6 0 4 1 6 0 M4 16l2-5h12l2 5 M12 11V4 M12 4l5 7",
    "page": "M6 3h9l5 5v13H6z M14 3v6h6 M9 13h6 M9 17h6",
    "shield": "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
    "prev": "M15 18l-6-6 6-6",
    "next": "M9 18l6-6-6-6",
    "person": "M12 3a4 4 0 100 8 4 4 0 100-8z M4 21a8 8 0 0116 0",
    "moon": "M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z",
    "sun": "M12 8a4 4 0 100 8 4 4 0 100-8z M12 2v2 M12 20v2 M4.9 4.9l1.4 1.4 "
    "M17.7 17.7l1.4 1.4 M2 12h2 M20 12h2 M4.9 19.1l1.4-1.4 M17.7 6.3l1.4-1.4",
}
