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
    "7.0.0": [
        "Notifications are on your Profile (the person icon): replies to your "
        "feedback, content changes and updates.",
        'Choose which changes you hear about under "Notify me when something is…".',
        "Send feedback from your Profile, with a title. Your conversations are "
        "under History.",
        "Search finds Library pages too.",
        "Admins: Your contributions lists everything you've added and edited.",
    ],
    "8.0.0": [
        "Pages you've opened now really work with no signal, and if one isn't "
        "saved you'll see which pages are.",
        "Invite people from your Profile, and see who's waiting and who's joined.",
        "Ask to change your name from your Profile.",
        "The Library is tidier: IO Boards, M System and EURIECA are folders, and "
        "other notes are under Other.",
        "The interactive viewers are on the Turbine Map page.",
        "Something missing? Use Let us know on any page.",
        "Admins: move Library pages between folders, and add a page in one step.",
    ],
}
LATEST = max(NEWS, key=lambda v: tuple(int(n) for n in v.split(".")))
