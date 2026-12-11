"""What's new in each release, put in everyone's notifications once. Add an entry
for each release that has something people will notice."""

NEWS = {
    "6.1.0": [
        "Install it as an app, and pages you've opened work with no signal.",
        "A Turbine Map, and each turbine shows its position, lights and fog horn.",
        "Tidal turbines show estimated access times for each vessel.",
        "Settings is under the person icon: theme and email choices.",
        "Admins: everything is now under the Admin tab.",
    ],
    "6.4.0": [
        "Notifications are on your Profile (the person icon): replies to your "
        "feedback, content changes and updates.",
        'Choose which changes you hear about under "Notify me when something is…".',
        "Send feedback from your Profile, with a title. Your conversations are "
        "under History.",
        "Search finds Library pages too.",
        "Admins: Your contributions lists everything you've added and edited.",
    ],
}
LATEST = max(NEWS, key=lambda v: tuple(int(n) for n in v.split(".")))
