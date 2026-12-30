# turbine-tech-assist

[![PyPI](https://img.shields.io/pypi/v/turbine-tech-assist)](https://pypi.org/project/turbine-tech-assist/)
[![Python](https://img.shields.io/pypi/pyversions/turbine-tech-assist)](https://pypi.org/project/turbine-tech-assist/)
[![CI](https://github.com/Adz1DoubleD/turbine-tech-assist/actions/workflows/ci.yml/badge.svg)](https://github.com/Adz1DoubleD/turbine-tech-assist/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/pypi/l/turbine-tech-assist)](LICENSE)

A website for wind turbine technicians: search fault codes, spare parts, task lists and the library, look up turbines on a site map (serials, positions, lights, tidal access and links to interactive viewers), check the offshore weather and tides, see the ships around the farm, and read the library of guides, documents, photos and IO board pin-outs. People sign up with their email. Everyone can add and fix codes, parts, task lists and Library pages; admins approve users' changes before they go live.

It's a Python package that a host application installs and starts, or that runs on its own. All site-specific content lives in its own database and file storage; nothing private lives in this repo.

## Install

```bash
pip install turbine-tech-assist
```

The package installs as `turbine-tech-assist` and imports as `turbine_tech_assist`.

## Use

On its own (reads a `.env` in the current folder):

```bash
python -m turbine_tech_assist
```

It serves the website on `PORT` (default 8080) at `/turbine-tech-assist`, and `/` goes there. Standalone also uses `FILES_DIR` (default `media`) and `SENTRY_DSN` (Sentry is off when unset; errors are tagged with the release, `turbine-tech-assist@<version>`).

Inside a host application that runs an `aiohttp` web server:

```python
from aiohttp import web
from turbine_tech_assist import (
    add_web_routes,
    start_turbine_tech_assist,
    stop_turbine_tech_assist,
)

await start_turbine_tech_assist("TURBINE_TECH_ASSIST_", timezone="Europe/London")
app = web.Application()
add_web_routes(app)  # at /turbine-tech-assist; pass prefix= for another path
...
await stop_turbine_tech_assist()
```

`start_turbine_tech_assist` connects to the database, creates any missing tables and loads everything. It refuses to start, listing what's missing, without `DB_URL`, `SECRET_KEY` and `OWNER_EMAIL`.

`turbine_tile(href=None)` gives a tile for the host's home page: `{"title": "Turbine Tech Assist", "sub": "Faults, parts and task lists", "href": ..., "note": "3 alerts"}`. `href` defaults to `WEBSITE_URL`, else `/turbine-tech-assist/`. `note` counts what waits for the owner, the same as their badges, and is empty when nothing does, so a host can light the tile while it isn't.

## Settings

Settings are read from the environment, with an optional prefix (the first argument to `start_turbine_tech_assist`, such as `TURBINE_TECH_ASSIST_` inside a host so the names never clash with the host's own). Any keyword passed to `start_turbine_tech_assist()` overrides the environment.

| Setting | Environment variable | Purpose |
|---|---|---|
| `db_url` | `DB_URL` | MySQL database, e.g. `mysql://user:pass@host:3306/db`. Required |
| `secret_key` | `SECRET_KEY` | A long random string that signs logins and email links. Required; changing it logs everyone out |
| `owner_email` | `OWNER_EMAIL` | The owner's email. Whoever signs up and confirms it becomes the owner |
| `name` | `SITE_NAME` | Shown on pages and in emails. Default `Turbine Tech Assist` |
| `allowed_email_domains` | `ALLOWED_EMAIL_DOMAINS` | Work email domains, such as `example.com` (several separated by commas; subdomains count). Only these can create an account. Unset: any email can |
| `push_key` | `PUSH_KEY` | Turns on phone notifications: a private key that signs them. Make one with `python -c "from turbine_tech_assist.push import new_key; print(new_key())"` and keep it secret; changing it means phones have to allow notifications again. Unset: no phone notifications |
| `website_url` | `WEBSITE_URL` | The site's full address, such as `https://example.com/turbine-tech-assist`, for links in emails |
| `wtg_prefix` | `WTG_PREFIX` | Prefix for turbine IDs, e.g. `WT` turns `A5` into `WTA05` |
| `part_no_label`, `stock_no_label`, `location_label` | `PART_NO_LABEL`, `STOCK_NO_LABEL`, `LOCATION_LABEL` | What a spare part's two numbers and its location are called. Default `Part No`, `Stock No` and `Location` |
| `timezone` | `TIMEZONE` | Used for edit timestamps and the weather. Default `Europe/London` |
| `smtp_user`, `smtp_password` | `SMTP_USER`, `SMTP_PASSWORD` | Login for sending email (see [Email](#email)) |
| `smtp_host`, `smtp_port` | `SMTP_HOST`, `SMTP_PORT` | Only for a provider other than Gmail. Default `smtp.gmail.com`, `587` |
| `smtp_from` | `SMTP_FROM` | The address emails come from, when it isn't `SMTP_USER` (for a sending service). Default `SMTP_USER` |
| `r2_account_id`, `r2_access_key_id`, `r2_secret_access_key`, `r2_bucket` | `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` | Cloudflare R2 storage for photos and PDFs (see [Photos and PDFs](#photos-and-pdfs)) |
| `cefas_buoy` | `CEFAS_BUOY` | CEFAS WaveNet buoy ID for sea state; turns on the Weather tile |
| `windquest_api_key`, `windquest_api_token` | `WINDQUEST_API_KEY`, `WINDQUEST_API_TOKEN` | WindQuest credentials for wind, lightning and tides |
| `windquest_location` | `WINDQUEST_LOCATION` | Preferred WindQuest forecast location (falls back to the main one) |
| `files_dir` | `FILES_DIR` (standalone) | Folder for photos and PDFs when R2 isn't set up, e.g. `pdf/manual.pdf` inside it |
| `test_mode` | `TEST_MODE` | `1` while testing: emails are printed instead of sent. Off by default |

**The secret key** is a password only the site knows. It signs each login cookie, the links in emails (confirming an email, choosing a new password, invites) and the token on every form, so nobody can fake a login or make up a working link. Nobody types it in; make a long random one once and keep it in the host's settings:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Keep it private. Changing it logs everyone out and stops links already sent from working, which is also what to do if you think it has leaked.

## Accounts

**Create an account** asks for a full name (first and last), email and password, then emails a link to confirm the email (valid 48 hours). Confirming it gives access straight away, with no one to approve. With `ALLOWED_EMAIL_DOMAINS` set, only those work emails can sign up. The owner can remove anyone's access on their page under People, and confirming again doesn't bring it back.

Anyone with access can **Invite Someone** from the top of the **People** page: the person gets an email saying who invited them, with a sign-up link (valid 7 days) for that address that needs no confirming. Invites from anyone but the owner must use an `ALLOWED_EMAIL_DOMAINS` address; the owner's work with any email, and only the owner can tick **Invite as admin**, which makes them an admin when they sign up. Each account keeps who invited it. The invite page lists your invites still **Waiting** (until they're used or their link runs out) and those **Accepted**. An address with an invite waiting, or an account, can't be invited again, and everyone but the owner can send 10 a day. The **Invite someone** row on Profile shows how many of yours are waiting. Waiting invites are kept in `site_settings`, so this holds across restarts; one is cleared when that person signs up, with the link or without. On People, everyone sees how many of each person's invites were accepted; tapping that number on their page lists the people they invited. Only the owner sees who invited each person. Accounts are numbered 1, 2, 3… in the order they're made. To change their name, people use **Change your name** on their Profile; the owner approves or denies it on the Admin page, and can change anyone's name straight away on their page.

**Forgot your password?** emails a link to choose a new one (valid 1 hour, works once); logged in, **Change your password** on Profile sends the same link. Five wrong passwords lock an account for 15 minutes. Passwords are stored with scrypt in the `users` table.

**My Devices.** Every login is a device, named from its browser (like *iPhone · Safari*), kept in `users.devices` with when it was last used. **My Devices** on Profile lists them: this device can be renamed and logged out; any other can be logged out, or all of them at once with **Log Out All**, which also removes their fingerprints and notifications. The owner can **Log Out All Their Devices** on anyone's page. Logging a device out works straight away.

**Fingerprint login.** **Fingerprint or Face ID** under My Devices turns it on for that device (a passkey, kept in `users.passkeys`); the login page then offers **Log In with Fingerprint or Face ID**, with no email or password to type. The fingerprint never leaves the device; the site keeps only a public key. After logging in on a new touch device, one **Set up this device** popup offers Notifications and Fingerprint or Face ID, asked once per device. A phone that already has a key for the account is told to log out and use it.

Access is checked on every page, so someone who loses access loses the site straight away. A login lasts 30 days, in a signed cookie, and every form carries a token so other sites can't submit it.

## Who can change what

The same rules cover fault codes, spare parts, task lists and the Library (pages, folders and a page's photo or PDF):

| | Owner and admins | Users |
|---|---|---|
| View | ✅ | ✅ |
| Add | ✅ Live at once | Waits for an admin to approve it |
| Edit anything | ✅ Live at once | Waits for an admin to approve it |
| Remove | ✅ At once | ❌ |
| Approve or decline what users send | ✅ Never their own | ❌ |
| Undo an edit, from the entry's edit history | ✅ | ❌ |

Only the owner makes admins (**Invite as admin**, or **Make Admin** on someone's page under People), imports, reads feedback and answers access and name requests. Vessels, tidal turbines, export and stats are for admins.

**Waiting for approval.** A user's new entry is saved but hidden: only they see it, on **Waiting for Approval** (from Profile), where they can keep changing it or **Withdraw** it. A new folder and everything they build inside it (folders, pages, files) is one submission, and so is a new page with its file. An edit of something live is kept on that entry until it's decided, one at a time per entry; while one waits, the entry says so and no other change can be sent. A waiting entry keeps its number or title, so nobody else can add the same one meanwhile. Each user can have 20 waiting at once. Admins decide in **Waiting for Approval** at the top of the **Admin** page, oldest first: a new entry shows everything in it, and an edit shows the old and new side by side. **Approve** puts it live; **Decline** asks why, and the user is told with the reason. The first admin to decide wins; if the user changed it after the admin opened it, the admin is asked to look again. If an admin changes or removes an entry while a user's edit waits on it, that edit is declined with "The entry changed since you edited it", and removing a folder declines anything waiting inside it. Declined and withdrawn files are deleted from storage.

**History and counts.** Each entry keeps who added it and when, and every edit with who, when and what changed; tapping a name opens that person. Admins see the full **Edit history** on the entry, each edit with **Undo**, which only works while the entry still has what that edit saved. An undo is kept as an edit marked undo. People are kept as their account number and named from the users list, so a rename shows everywhere at once. **People** (on Home, at the bottom) lists everyone with access, most contributions first: **Added** counts each approved fault code, part, task list and Library page (not folders or files), **Edited** each approved edit (not undos), and **Invites** how many people they've brought in. Admins also see emails and when people were last seen; the owner also sees who invited whom and accounts without access. Removals aren't counted. Tapping a count lists the work.

**Notifications** come in folded cards, one per kind, each line with its own buttons and a coloured edge: teal when something's waiting on you, grey when it's just to read. Everyone's are at the top of their **Profile**, with a count on the person icon: **Account** (news about their own account), **Contributions** (what was approved or declined, with the reason) and **Feedback Replies**, each line with ✕, each card with **Clear**, and **Clear All**. The owner's **People** card (who's joined, access and name requests, Approve or Deny) and **New Feedback** are on the Admin page. The Admin tab's count is the submissions waiting, plus the owner's requests and new feedback.

**Phone notifications.** With `PUSH_KEY` set, phones get the same notifications as a push, like any app; admins' phones also get each new submission (one per submission, cleared for every admin once one decides), and the owner's each new request, feedback and person who joins. After logging in on a phone, the **Set up this device** popup offers **Notifications**: one tap, then **Allow** on the phone's own question (browsers insist on that tap); **Not Now** hides it, and **Notifications** under My Devices on Profile turns it on again, or off for that device. It's the only switch: on means everything, off means nothing on that device, and the cards on the site always show everything. Tapping a notification opens its page and marks it seen on the site; clearing one on the site removes it from the phone. Computers, and phones just browsing in Chrome, are never asked: it only appears inside the installed app. On an iPhone it works once the site is added to the Home Screen. Each person's phones are kept in `users.push`, and a phone that stops taking notifications is forgotten.

**Search.** One search covers the Library, fault codes, spare parts and Task Lists, in that order, up to 10 of each with **Show all** for the rest (up to 100, then a line asking for another word; the Spare Parts page works the same way from 20). Words match where a word starts, so "low" finds "lower" but not "below", and a pin typed with a space ("DI 5") is read as one word. A Library page shows the lines on it that hold every word, so searching an input's name shows its pin.

**Problems and ideas.** Mistakes in an entry are fixed by editing it. For anything about the website itself, people use **Report a problem or idea** under Account on Profile, with a title and a message. The owner answers under **Admin › Feedback**, and the person sees each conversation, folded under its title, on **Problems and Ideas** and can reply back. Every message is kept. **Admin › Stats** shows admins what people search for most, what they searched for and didn't find, and the most opened fault codes and Library pages.

**Vessels** (**Admin → Vessels**) are for admins only: any admin can add, change or remove a boat straight away.

## Email

Emails are only about getting in to your own account: confirming the email, choosing a new password, an invite, and the owner letting someone in or turning them down. The owner gets no emails about the site: requests, feedback and new people are notifications on the **Admin** page and their phone.

They're sent through SMTP (on port 587 with STARTTLS), so any email provider that gives you SMTP details works. Three common ways:

**A Gmail address.** Turn on 2-Step Verification for it, create an [app password](https://myaccount.google.com/apppasswords), and set:

```
SMTP_USER=your.address@gmail.com
SMTP_PASSWORD=abcdefghijklmnop
```

The password is the 16-letter app password, without spaces.

**A mailbox on your own domain**, such as Google Workspace. Same as Gmail, with your domain address as `SMTP_USER` and an app password for it. For a provider other than Google, also set `SMTP_HOST` (and `SMTP_PORT` if it isn't 587) to the SMTP server it gives you:

```
SMTP_HOST=smtp.example-provider.com
SMTP_USER=alerts@example.com
SMTP_PASSWORD=...
```

**A sending service on your own domain**, such as [Brevo](https://www.brevo.com) or [Resend](https://resend.com). Good when you only need to send, not receive, and most have a free plan that's plenty for this. Add your domain in the service and the DNS records it gives you (they prove you own the domain and keep the emails out of spam), create an SMTP login, and set the address the emails come from in `SMTP_FROM`, since the login usually isn't an email address:

```
SMTP_HOST=smtp.example-service.com
SMTP_USER=the-login-it-gives-you
SMTP_PASSWORD=the-smtp-key-it-gives-you
SMTP_FROM=alerts@example.com
```

Once the domain is verified, `SMTP_FROM` can be any address on it, such as `noreply@example.com`, without that mailbox existing. Replies to it are lost, so use an address you read if you want them. A Gmail or mailbox login can only send from its own address (or an alias you've confirmed), so leave `SMTP_FROM` unset for those.

To check it works, use **Forgot your password?** on the login page with your own email. If nothing arrives, a refused login goes to Sentry; the email server being down or slow is only a warning line in the server log.

## Photos and PDFs

Photos and PDFs on Library pages are served only to people who are logged in. With [Cloudflare R2](https://developers.cloudflare.com/r2/) set up, a new file goes straight into R2 and is on the site at once; the site reads files from R2 and falls back to `files_dir`. Make a private bucket and an API token with **Object Read & Write** on it, and set the four `R2_` settings. Without R2, new files are saved in `files_dir`.

Files are stored at paths like `pdf/Torque Chart.pdf`, the same in R2 and `files_dir`, so existing files can be copied across as they are. Admins replace or remove a file at once; a user's new or replacement file waits for approval.

## Database

MySQL, via `DB_URL`. Any missing tables are created on start (existing ones are never changed): `codes`, `parts`, `users` (everyone: name, email, password, role, last seen, the newest notifications they've cleared, any access request waiting for the owner, the phones they get notifications on in `push`, the devices they're logged in on in `devices`, and their fingerprint keys in `passkeys`), `library` and `attachments` (the library, IO board pin-outs included), `wtgs` (turbine serials, IPs and positions), `task_lists`, `vessels` (the boats crews use, with their draft and sail time), `feedback` (conversations between people and the owner, one row per message, titled by the first), `notifications` (one row per notification for one person), `stats` (how often each search was made and whether it found anything, and how often each fault code and library page is opened; no record of who), and `site_settings` (single values: settings admins change on the site such as the interactive viewers, and the site map's saved cables and other wind farms). Fault codes, parts, task lists and the library each have `status` (live, or waiting for approval) and `pending` (a user's edit waiting on a live entry).

Upgrading to 2.0 from an older version: as existing tables are never changed, add the two new `users` columns first, with `ALTER TABLE users ADD COLUMN devices MEDIUMTEXT NULL, ADD COLUMN passkeys TEXT NULL`. Nobody is logged out: logins from before 2.0 become devices on their next visit.

Each spare part has a unique `part_no`, an optional `stock_no` and `location`, and a description. Search finds a part by either number, its location or its description; when some parts have every word searched for, only those are shown, and parts with just some of the words or a similar spelling only show when nothing has them all. The Spare Parts page says how many match and shows the first 20.

## Library

Pages have readable addresses, built in one place (`page_path` in `helpers.py`). A fault code is `codes/14006`. A library page is its folders then its own title in words, such as `library/gearbox/oil-change`; renaming or moving a page changes its address. A vessel is its row number then its name, such as `vessels/3-windcat-38`.

The library lives in the `library` table, one row per page or folder, with photos and PDFs in `attachments`. Pages and folders are added with **Add** in the bottom bar → **Library**, in two steps: where it goes and its title, which stops if that folder already has it and shows similar titles from anywhere in the library before going on; then whether it's a page or folder, its text and any file. Anyone can edit or move them from each page (a user's change waits for approval), and admins can remove them: **Move** puts a page or folder (with everything in it) into another folder or onto the homepage, as long as no page there has the same title. A folder can only be removed once it's empty, and folders list their pages A–Z, with numbers in number order and a folder called "Other" always last (the homepage list too). Titles are up to 60 characters and must differ from the others in the same folder, compared as they appear in the address (so "Oil & Grease" and "Oil Grease" count as the same); "new", "edit" and "remove" can't be used, as the site's own addresses use them.

IO board pin-outs are library pages in an **IO Boards** folder, one per board, edited like any other page: the CAN node first, then each section as a heading with one bullet per pin: the pin in bold, then what it's for.

Page text has one format: a `*Heading*` on its own line, `- ` at the start of each bullet, and a blank line between sections; a heading on its own above other headings groups them. Within a line: `*bold*`, `_italic_`, `` `code` `` and `[links](https://…)`. Text is tidied into this format when it's saved, so other bullet marks (`•`, `├`, `└`), `Heading:` lines and runs of plain lines become headings and bullets; a single line on its own is left as it is.

## Turbines and Task Lists

Turbines live in `wtgs` and task lists in `task_lists`. Their pages only appear once there's at least one. Task lists are added with **Add** and changed or removed from **Edit** on the Task Lists page; a number that's already used is refused, never overwritten.

### Importing them

The owner keeps these up to date with a CSV file on the **Import** page. To start from what's there now, use **Export**, edit the file in a spreadsheet, and upload it back, saved as *CSV UTF-8*. The site checks every row first and lists any problems with their row numbers, then shows how many are new, changed and removed before you confirm. An import replaces the whole list, so anything not in the file is removed.

**Turbines** (`wtgs`):

| Column | Meaning |
|---|---|
| `name` | The turbine: `WTG_PREFIX`, a row letter and a two-digit number, e.g. `WTA05`, or an offshore substation: `WTG_PREFIX`, `OSS` and a number, e.g. `WTOSS1`. Technicians look them up as `A5` or `OSS1`; substations don't count towards the number of WTGs and can leave `serial` and `ip` blank |
| `serial` | Serial number |
| `ip` | IP address |
| `latitude`, `longitude` | Optional position in decimal degrees (south and west are negative). The turbine's page shows it, with an **Open in Maps** button |
| `aviation_light`, `navigation_light`, `fog_horn`, `wave_radar` | Optional `yes` or blank. Each one shown in its own box on the turbine's page |
| `bank_height` | Optional, for a **tidal** turbine: how far the seabed there stands above Chart Datum, in metres (negative when it's below). Blank: not tidal |

```csv
name,serial,ip,latitude,longitude,aviation_light,navigation_light,fog_horn,wave_radar,bank_height
WTA01,1000001,192.0.2.11,51.5,1.5,yes,yes,yes,,0.8
WTA02,1000002,192.0.2.12,51.504,1.493,yes,,,,
WTB01,1000101,192.0.2.21,,,,,,,
```


**Task Lists** (`task_lists`):

| Column | Meaning |
|---|---|
| `number` | The Task List's number, up to 4 digits |
| `name` | The Task List's name, up to 160 characters |

```csv
number,name
1,Pump Retrofit
2,Pump Seals
```

### Tidal access

A tidal turbine's page shows, for today and tomorrow, when each vessel (**Admin → Vessels**) can reach it: while the tide is at least the vessel's draft + the water under the keel (1 m to start; change it under **Admin → Vessels**) + the bank height, within the 10 hours from its sail time (the whole day if it has none). The water height comes from WindQuest's hourly water level at the forecast location nearest the turbine, which includes storm surge, turned into a height above Chart Datum with the "mean sea level above Chart Datum" figure on **Admin → Tidal Turbines** (an estimate until an admin saves the figure from the chart). If those levels aren't available, it falls back to the high and low waters of your WindQuest tide station, with a smooth curve between them. Either way it needs the WindQuest settings; without them it says the tide times aren't available. It's a guide for planning, not a substitute for the skipper's own check. Admins can make a turbine tidal, change its bank height or make it not tidal under **Admin → Tidal Turbines**, without a whole import.

### Turbine Map

When turbines have positions, the Turbine Map page and each turbine's page show a site map you can drag and zoom ([Leaflet](https://leafletjs.com), served by the site so it works with no signal once loaded). It draws over [OpenStreetMap](https://www.openstreetmap.org) tiles, with two buttons:

- **Cables** (on to start with): your farm's subsea cables and export cable corridor, if you've saved them. They're a one-off copy kept in `site_settings` under `map:cables` (lines) and `map:corridors` (areas), as `{"at": <time>, "data": [...]}`; nothing is fetched for them. Cable routes are approximate: not for anchoring or digging. If you use The Crown Estate's open data for a corridor, the map shows their attribution.
- **Other wind farms** (off to start with): outlines, names, size and turbine count of every operating or building offshore wind farm around the UK and nearby Europe, from [EMODnet Human Activities](https://emodnet.ec.europa.eu/en/human-activities). They're fetched in the background at most once a month and kept in `site_settings` (`map:windfarms`), so pages never wait for them and restarts don't ask again; when EMODnet doesn't answer it backs off, from 10 minutes up to 6 hours.

None of this needs an account or key; the map tiles need signal.

Below the map, **Interactive Viewers** lists links to outside viewers (such as 3D models of a turbine or substation), each with an **Open** button and its login if it has one. Admins change them with **Edit** under the list. They're kept in `site_settings` under `viewers`, as a list of `{"name", "link", "user", "password"}`, and only appear once there's at least one.

## Weather

With `CEFAS_BUOY` or the WindQuest settings, a **Weather** tile appears on the home page. Its page has a button for each day this week, Today and Tomorrow then the days by name. Later days go from 06:00 every three hours, like tomorrow. The buoy forecasts about five days ahead, so the last days have WindQuest's waves only. Each day shows:

- **Lightning, icing and poor visibility** first, when WindQuest forecasts any.
- **Sea state**: WindQuest's wave forecast by the hour, with the buoy's forecast beside it while it reaches that far.
- **Cefas buoy** (today only): the latest wave height from the CEFAS WaveNet buoy, its chart, and **View on Cefas**.
- **Wind** by the hour, with gusts, hub-height wind and direction, for `WINDQUEST_LOCATION`, and the day's daylight hours.
- **Tides**: high and low waters at your WindQuest tide station, with the storm surge when it's 0.2 m or more.

The colours follow the limits set on your WindQuest account.

The weather page isn't kept on phones for no signal, so it's never out of date.

## Live Vessels

Once any turbine has a position, a **Live Vessels** tile appears on the home page next to Weather. Its page shows MarineTraffic's free live map of every ship around the farm, centred on the middle of the turbines; tap a ship for its name, speed and where it's heading. It needs no settings or account. The map is MarineTraffic's own page, so it can't show only your vessels or add the turbines to it. MarineTraffic can't be told the site's theme, so in dark mode the site flips the light map's colours to make it dark (picking MarineTraffic's own Dark map from the map's top button would then show light). Like the weather, it needs signal.

## Backups

Everything lives only in the database, so keep a copy: **Export → Everything (ZIP)** (owner only) downloads one ZIP with a CSV each for the library, turbines, task lists, vessels, interactive viewers, fault codes and spare parts. The turbine and Task List files are in the import format. Photos and PDFs aren't in it; they're in R2 or `files_dir`, listed in `library.csv`.

## Hosting

The site needs a public address with HTTPS, so its login cookie is safe. Hosts like Heroku give you one.

- **Inside a host:** call `add_web_routes(app)` on the host's own `aiohttp` app, as above.
- **On its own domain inside a host:** `add_web_routes(app, domain="example.com")` serves the site at the root of that domain (`example.com/search` rather than `/turbine-tech-assist/search`), while the host's other addresses carry on as before. Add it before the host's own routes, and set `WEBSITE_URL` to `https://example.com` so email links match.
- **On its own:** `python -m turbine_tech_assist` serves it on `PORT`. Heroku sets `PORT` for you.
- **Behind a proxy:** the site reads `X-Forwarded-Proto` to tell it's on HTTPS, so its login cookie is only sent over HTTPS. Heroku and most proxies set it.

Profile ends with a **Developer** section for everyone: the version that's running, with links to the source code and release notes. They come from `[project.urls]` in `pyproject.toml`, so a site running the package from PyPI links here; if you run a fork, point those at your own repository.

On a phone, the **Install** button at the top adds it to the home screen, where it opens full-screen like an app (on iPhone, the button shows how to do it from the Share menu). Pages someone has opened are kept on their phone, so they still open with no signal.

To try changes on a copy of your live data, on a computer or a phone, see [Try it on real data](CONTRIBUTING.md#try-it-on-real-data).

## Run it yourself

You need Python 3.12+ and a MySQL database. Any MySQL works (a local install, or a free hosted one such as JawsDB). The `docker run` line below is the quickest way if you have [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed; skip it otherwise.

```bash
git clone https://github.com/Adz1DoubleD/turbine-tech-assist
cd turbine-tech-assist
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -e ".[dev]"

docker run -d --name ts-db -p 3306:3306 -e MYSQL_ROOT_PASSWORD=dev -e MYSQL_DATABASE=ts mysql:8

cp .env.example .env               # Windows: copy .env.example .env
```

In `.env`, set `DB_URL`, a `SECRET_KEY` and `OWNER_EMAIL`, plus `TEST_MODE=1` so emails are printed instead of sent. Then:

```bash
python -m turbine_tech_assist
```

Open http://localhost:8080, create an account with your `OWNER_EMAIL`, and open the confirmation link printed in the terminal. Tables are created on first start, and a new database starts empty. Stop with Ctrl+C.

## Development

```bash
pip install -e ".[dev]"
pre-commit run --all-files
pytest
```

CI fails if any document, image or spreadsheet file is committed, or if the package imports anything from a host application. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to make a change.

## Licence

[MIT](LICENSE). The licence covers the code only; site content is not part of this repository.
