"""What's new in each release, shown once on the home page and emailed to people
who asked for new-feature emails. Add an entry for each release that has
something people will notice."""

NEWS = {
    "6.1.0": [
        "Install it as an app, and pages you've opened work with no signal.",
        "A Turbine Map, and each turbine shows its position, lights and fog horn.",
        "Tidal turbines show estimated access times for each vessel.",
        "Settings is under the person icon: theme and email choices.",
        "Admins: everything is now under the Admin tab.",
    ],
}
LATEST = max(NEWS, key=lambda v: tuple(int(n) for n in v.split(".")))
