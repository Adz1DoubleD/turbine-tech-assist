"""What's new in each release, shown once on the home page and emailed to people
who asked for new-feature emails. Add an entry for each release that has
something people will notice."""

NEWS = {
    "6.1.0": [
        "Install the site as an app with the Install button at the top.",
        "Pages you've opened before now work with no signal.",
        "Settings has moved to the person icon at the top, with Light, Dark or Auto.",
        "You can choose to get emails when things are added, edited or deleted, "
        "and about new features, in Settings.",
        "Admins: everything for admins is now under the Admin tab, with one "
        "Add Entry page.",
    ],
}
LATEST = max(NEWS, key=lambda v: tuple(int(n) for n in v.split(".")))
