# turbine-tech-assist

A Telegram bot for field technicians: search fault codes and spare parts, look up turbine info, IO board pin-outs and task lists, and browse reference content (text, documents, photos). Access is by approval, with admins who can add and edit codes, parts and content from inside the bot.

It is a Python package that a host application installs and starts, or that runs on its own. All site-specific content lives in the host's database and files folder; nothing private lives in this repo.

## Install

```bash
pip install turbine-tech-assist
```

The package installs as `turbine-tech-assist` and imports as `turbine_tech_assist`.

## Use

Inside a host application:

```python
from turbine_tech_assist import (
    start_turbine_tech_assist_bot,
    stop_turbine_tech_assist_bot,
)

await start_turbine_tech_assist_bot(
    share_with=main_application, files_dir=Path("media")
)
...
await stop_turbine_tech_assist_bot()
```

`share_with` is optional: pass the host's `Application` when the host shows the Turbine Tech Assist content too, so both bots use the same loaded codes, parts and users.

A host can import these from `turbine_tech_assist` and rely on them between releases:

- `turbine_tech_assist_block(context)` is Turbine Tech Assist's main menu as a block, and `handle_button` and `handle_text_input` handle what happens next in the host's bot. Forward any button whose data starts with `turbine:` to `handle_button`.
- `weather_block(is_tomorrow=False, brief=False, base=..., back=..., close=False)` is the 🌦 Weather screen (sea state and WindQuest wind, lightning and tides), with `brief=True` for a short summary such as a daily message. `base` and `back` set the button data so the host can route them.
- `await get_windquest_service()` returns `True` when WindQuest answers with a forecast, for a host's own health check.
- `add_web_routes(app, prefix="/turbine-tech-assist")` adds the Turbine Tech Assist website to the host's `aiohttp` web app. See [Website](#website).

On its own (reads a `.env` in the current folder):

```bash
python -m turbine_tech_assist
```

Standalone also uses `FILES_DIR` (default `media`) and `SENTRY_DSN` (Sentry is off when unset).

The settings below are read from the environment; any keyword passed to `start_turbine_tech_assist_bot()` overrides the environment.

Inside a host (with `share_with`), the same names are read with a `TURBINE_TECH_ASSIST_` prefix, such as `TURBINE_TECH_ASSIST_BOT_TOKEN` and `TURBINE_TECH_ASSIST_DB_URL`, so they never clash with the host's own settings. Pass `env_prefix=` to use a different prefix. Settings the host already has, like the owner and alerts chat, can be passed as keywords instead.

| Setting | Environment variable | Purpose |
|---|---|---|
| `name` | `BOT_NAME` | Shown in screens and messages ("*name* Bot"). Default `Turbine Tech Assist` |
| `wtg_prefix` | `WTG_PREFIX` | Prefix for turbine IDs, e.g. `WT` turns `A5` into `WTA05` |
| `part_no_label`, `stock_no_label`, `location_label` | `PART_NO_LABEL`, `STOCK_NO_LABEL`, `LOCATION_LABEL` | What a spare part's two numbers and its location are called: usually the maker's number, your own stock number and the stores shelf. Default `Part No`, `Stock No` and `Location` |
| `token` | `BOT_TOKEN` | Bot token from @BotFather (see [Create your Telegram bot](#create-your-telegram-bot)) |
| `owner_id` | `OWNER_ID` | Your Telegram user ID; the owner approves access and admins ([how to find it](#your-telegram-user-id)) |
| `alerts_chat_id` | `ALERTS_CHAT_ID` | Group or channel for everything the bot reports: new users, access requests, change notices, feedback, delete requests, ↩️ Undo, files to save and the *What's new* note. Defaults to the owner's private chat ([setting one up](#an-alerts-group-or-channel)) |
| `timezone` | `TIMEZONE` | Used for edit timestamps and weather. Default `Europe/London` |
| `test_mode` | `TEST_MODE` | `1` while testing: notifications and broadcasts only reach the owner, and errors print a traceback. Off by default |
| `announce_updates` | `ANNOUNCE_UPDATES` | `0` to stop the owner being offered each release's *What's new* note. On by default ([release notes](#release-notes-for-users)) |
| `moved` | `MOVED` | `1` once everyone should use the website instead: the bot (and a host's Turbine menu) then answers everything with a link to `WEBSITE_URL` and does nothing else |
| `allowed_email_domains` | `ALLOWED_EMAIL_DOMAINS` | Work email domains, such as `example.com` (several separated by commas; subdomains count). Only these can create an account, and confirming the email gives access straight away, with no owner approval. Unset: anyone can sign up and the owner approves each person |
| `files_repo` | `FILES_REPO` | GitHub repo that holds `files_dir`, as `owner/name`. With a token, **💾 Save** commits new photos and PDFs there instead of to `files_dir` ([details](#photos-and-pdfs-on-content-pages)) |
| `files_repo_branch` | `FILES_REPO_BRANCH` | Branch to save to. Default `main` |
| `files_repo_token` | `FILES_REPO_TOKEN` | Fine-grained GitHub token with *Contents: read and write* on that one repo only |
| `cefas_buoy` | `CEFAS_BUOY` | Cefas WaveNet buoy ID for sea state; enables 🌦 Weather |
| `windquest_location` | `WINDQUEST_LOCATION` | Preferred WindQuest forecast location (falls back to the main location) |
| `windquest_api_key`, `windquest_api_token` | `WINDQUEST_API_KEY`, `WINDQUEST_API_TOKEN` | WindQuest credentials for wind, lightning and tides |
| `website_url` | `WEBSITE_URL` | The website's address, such as `https://example.com/turbine-tech-assist`. Adds **🌐 Open Website** to the bot's main menu ([details](#hosting-the-website)) |
| `files_dir` | `FILES_DIR` (standalone) | Folder the content's photos and PDFs are kept in, e.g. `pdf/manual.pdf` inside it |
| `noise_filters` | — | Error messages to ignore. Defaults to common network blips |

## Database

MySQL, via `DB_URL`, e.g. `mysql://user:pass@host:3306/db`. It's required: the bot won't start without it, and never falls back to a host's own `JAWSDB_URL`, so it can't end up writing to the host's database. Tables are created on first start: `codes`, `parts`, `users`, `content` and `attachments` (the content, below), `io_boards` (every IO board pin-out, below), `wtgs` (turbine serials and IPs, below), `task_lists` (the task lists, below), `settings`, `requests` (access and admin requests waiting for the owner) and `delete_requests` (deletes by admins waiting for the owner).

Each spare part has a unique `part_no`, an optional `stock_no` and `location`, and a description. 🔍 Search Spare Parts finds a part by either number, its location or its description, and shows the numbers and location with their labels.


`settings` holds the owner's *Notify Users* toggles (`notify_added`, `notify_edited`, `notify_deleted`), set from **Admin Panel → 🔔 Notify Users**. Added and Deleted start on and Edited starts off, so small fixes don't message everyone; a row in `settings` overrides that. When one is off, that kind of code or part change is only sent to admins. Users are also told when a content page or a file on one is added, following the Added toggle; other content changes only go to the alerts chat. Users can turn notifications off for themselves from any notice or 👤 Settings.

### Links on content pages

A link written as `[name](https://…)` in a page's text becomes a **🔗 name** button under the page. A link with a login built in (`https://user:password@…`) can't be a button or a hidden link in Telegram, so it shows in the text as `name: https://…`, which is still tappable and keeps the login. If Telegram refuses a button for any other reason, the page shows its links as text instead. Bold, italic and tap-to-copy text that Telegram formats while you type are kept when a page is saved.

### Photos and PDFs on content pages

In the Turbine Tech Assist bot itself, admins can send a PDF or photo (up to 20 MB) when adding a page, or attach one from **Admin Panel → 📋 Edit Content**, then the page, **✏️ Edit → 📎 File**. Text sent with it becomes its caption, so the page text is limited to Telegram's 1024-character caption. Only the owner can replace or remove a file. When an admin adds one, the alerts chat gets **↩️ Undo**, which lets the owner take it off the page again. A host showing the content through `share_with` can't take files, because a Telegram file can only be resent by the bot that received it.

A new file works in the Turbine Tech Assist bot straight away. The bot also sends it to the alerts chat with the path to save it as in `files_dir` (for example `pdf/manual.pdf`), and lists it under **Admin Panel → 📎 Pending Files** until it's there. Hosts show files from `files_dir`, so until it's saved a host shows "This document isn't available right now". On each start the bot marks pending files it finds in `files_dir` as saved.

The owner can tap **💾 Save** on that message, or in Pending Files, instead of saving it by hand; the result replaces the message's caption or shows at the top of the list. Without repo settings it saves the file straight into `files_dir`, which is all a bot on an ordinary server needs. On hosts that reset their disk on each restart, such as Heroku, a file saved that way only lasts until the next restart; the bot then notices it's gone and puts it back in Pending Files.

For those hosts, if `files_dir` is deployed from a GitHub repo, set `FILES_REPO` and `FILES_REPO_TOKEN` and the button becomes **💾 Save to Repo**: it commits the file to the same place in the repo, worked out from where `files_dir` sits under the folder the bot runs from (for a bot started from the top of its repo, `app/media` stays `app/media`), so it's in `files_dir` after the host's next deploy. Use a fine-grained token limited to that one repo with *Contents: read and write*; keep it in the host's environment, never in a file. If GitHub refuses (wrong token, missing folder, a file with that name already there), the owner is told why and the file stays pending.

## Who can change what

The same rules cover fault codes, spare parts and content:

| | Owner | Admin | Approved user |
|---|---|---|---|
| View | ✅ | ✅ | ✅ |
| Add | ✅ | ✅ Live at once | ❌ |
| Edit | ✅ | ✅ Live at once; the alerts chat gets the old text with **↩️ Undo** for the owner | ❌ |
| Delete | ✅ | Asks the owner in the alerts chat; the owner approves or keeps it from that message or **Admin Panel → 📥 Requests** (which also lists access and admin requests) | ❌ |

Undo only works while the item still has the text the admin saved; if it's been changed again since, the bot says so. Edits made before this version can't be undone, because their old text wasn't kept.

Approved users can tell the admins about anything missing or wrong with **💬 Feedback** on the Turbine Tech Assist bot's main menu (a host showing the content doesn't show it). Their message goes to `ALERTS_CHAT_ID` (or the owner when it isn't set) with their name and Telegram ID; nothing is stored.

## Content

Turbines live in `wtgs`, one row per turbine with its serial and IP, used by **🔍 Search WTG Serials**. A new database has no turbines; add them with the CSV import below.

IO board pin-outs live in `io_boards`, one row per pin with its board's ID, name and CAN node, in the order they're shown. A new database has no boards; add them with the CSV import below. The **🔌 IO Boards** and **🔍 Search WTG Serials** buttons only appear once there's at least one board or turbine.

Task lists live in `task_lists`, one row per task list with its number and name. **🧰 View Task Lists** on the main menu opens its own menu, like the IO boards. In it, **🔍 Search Task Lists** finds one by its number, or lists every task list with a word that matches, best matches first. A word with a typo still matches. **📋 All Task Lists** shows the whole list. Admins add one with **➕ Add Task List** (its number and name) and remove one with **🗑 Delete Task List**, in the bot or on the website's Task Lists page. Both ask "are you sure?" first, like adding or deleting a code or part. A number that's already used is refused, never overwritten, and an admin's delete waits for the owner like any other delete. **🧰 View Task Lists** only appears once there's at least one task list.

### Adding turbines, IO boards and task lists

Turbines, IO boards and task lists aren't edited from the content screens (single task lists can be added and deleted as above). The owner keeps them up to date with a CSV file: **Admin Panel → 📥 Import** in the Turbine Tech Assist bot, then **🔢 Turbines**, **📋 IO Boards** or **🧰 Task Lists**. To start from what's there now, use **📤 Export**, edit the file in a spreadsheet, and send it back, saved as *CSV UTF-8*. The bot checks every row first and lists any problems with their row numbers, then shows how many are new, changed and removed before you tap **✅ Import**. An import replaces the whole list, so anything not in the file is removed.

**Turbines** (`wtgs`):

| Column | Meaning |
|---|---|
| `name` | The turbine: `WTG_PREFIX`, a row letter and a two-digit number, e.g. `WTA05`. Technicians look it up as `A5` |
| `serial` | Serial number |
| `ip` | IP address |

```csv
name,serial,ip
WTA01,1000001,192.0.2.11
WTA02,1000002,192.0.2.12
WTB01,1000101,192.0.2.21
```

**IO boards** (`io_boards`), one row per pin, in the order they're shown:

| Column | Meaning |
|---|---|
| `board` | The board's short ID, used in its button: letters, numbers or `_`, e.g. `io1` |
| `board_name` | Name on the board's button and screen |
| `can_node` | Optional CAN node, shown under the board's name |
| `section` | Optional heading the pin is grouped under. Leave it blank on every pin for a board without headings; on a board that has some, blank ones go under **General** |
| `pin` | Pin or terminal label, e.g. `X1:1` |
| `description` | Optional: what's on that pin |

Every row for a board must have the same `board_name` and `can_node`.

```csv
board,board_name,can_node,section,pin,description
io1,IO Board 1,Node 1,Inputs,X1:1,Example signal
io1,IO Board 1,Node 1,Inputs,X1:2,
io1,IO Board 1,Node 1,Outputs,X2:1,Example relay
```

Exports also have `id` and `position` columns; the import ignores them and uses the order of the rows.

**Task lists** (`task_lists`):

| Column | Meaning |
|---|---|
| `number` | The task list's number, up to 4 digits |
| `name` | The task list's name, up to 160 characters |

```csv
number,name
1,Pump Retrofit
2,Pump Seals
```

Content lives in the `content` table, one row per page or folder, with photos and PDFs in `attachments`. Documents and photos are files in `files_dir`, and each attachment row holds its path relative to `files_dir`. On a new database there's no content yet.

Admins change the content from **Admin Panel → 📋 Edit Content**, which shows it as a list to browse; the pages themselves show no editing buttons. In any folder, **➕ Add Here** adds a page (text) or a 📁 folder (more pages) with a title and the text; a folder also has **✏️ Rename** and **🗑 Delete**, and tapping a page shows its text with **✏️ Edit** and **🗑 Delete**. The bot shows a preview before saving, and sends the text back if Telegram can't show its formatting. A folder can only be deleted once it's empty. Titles are up to 60 characters, can't contain `*`, `_`, `` ` `` or `[`, and must differ from the others in the same folder.

### Backups

Content lives only in the database, so keep a copy: **Admin Panel → 📤 Export → 📦 Everything (ZIP)** (owner only) sends one ZIP with a CSV each for content, IO boards, turbines, task lists, fault codes and spare parts. The turbine, IO board and task list files are in the import format. Photos and PDFs aren't in it; they're the files in `files_dir`, listed in `content.csv`.

## Website

A host that runs an `aiohttp` web server can show Turbine Tech Assist as a website too:

```python
from aiohttp import web
from turbine_tech_assist import add_web_routes

app = web.Application()
add_web_routes(app)
```

It sits under `/turbine-tech-assist` (pass `prefix=` for another path), after `start_turbine_tech_assist_bot` has started. Everyone approved gets the fault code, parts, WTG and task list searches, the IO boards, the weather, the content with its text, photos and PDFs, **💬 Feedback** and **👤 Settings**. Admins also add, edit and remove fault codes, spare parts and content pages (with a photo or PDF), see the users, and export tables. The owner also changes who has access or admin rights, decides access, admin and delete requests, saves pending files, imports turbines, IO boards and task lists, and sends broadcasts.

The bot and the website share the same rules in `turbine_tech_assist.actions`, so an edit on either is checked the same way, keeps the same history, sends the same alerts (with **↩️ Undo** for an admin's change) and needs the owner's approval to delete.

People log in with an email and password. **Create an account** asks for a name, email and password, then emails a link to confirm the email (valid 48 hours); after that they log in and ask for access. They see the site only once the owner has approved them, or they're an admin or the owner. With `ALLOWED_EMAIL_DOMAINS` set, only those work emails can sign up, and confirming the email lets them straight in; the owner can still remove anyone's access, and confirming again doesn't bring it back. **Forgot your password?** emails a link to choose a new one (valid 1 hour, works once). Five wrong passwords lock an account for 15 minutes. Passwords are stored with scrypt in the `accounts` table; accounts made on the website get user IDs from 10¹⁵ up, so they never clash with Telegram IDs. To carry an existing Telegram user over, add a row to `accounts` with their Telegram ID as `user_id`, `verified = 1` and any `password_hash` that isn't a real one, and they set a password with **Forgot your password?**.

Access is checked on every page, so someone who loses access loses the site straight away. A login lasts 30 days, in a signed cookie, and every form carries a token so other sites can't submit it.

Emails are sent through SMTP; with Gmail, create an [app password](https://myaccount.google.com/apppasswords) and set:

| Variable | What it is |
|---|---|
| `SMTP_USER` | The Gmail address the emails come from |
| `SMTP_PASSWORD` | Its 16-letter app password, without spaces |
| `SMTP_HOST`, `SMTP_PORT` | Only for another provider (default `smtp.gmail.com`, `587`) |

In test mode without these, emails are printed instead of sent.

To put it online, see [Hosting the website](#hosting-the-website).

Photos and PDFs are served only to people who are logged in and approved. With [Cloudflare R2](https://developers.cloudflare.com/r2/) set up, a file added in the bot or on the website goes straight into R2 and is on the website at once, with no saving step; the website reads files from R2 and falls back to `files_dir`. Make a private bucket and an API token with **Object Read & Write** on it, and set:

| Variable | What it is |
|---|---|
| `R2_ACCOUNT_ID` | Your Cloudflare account ID (on the R2 overview page) |
| `R2_ACCESS_KEY_ID` | The token's Access Key ID |
| `R2_SECRET_ACCESS_KEY` | The token's Secret Access Key |
| `R2_BUCKET` | The bucket's name |

Files go in the bucket at the same paths as in `files_dir`, such as `pdf/Torque Chart.pdf`, so existing files can be copied in as they are. Without R2, a new file goes to the alerts chat with **💾 Save**, and into Pending Files until it's in `files_dir`; until then its page says the file isn't on the website yet.

### Hosting the website

The website needs a public address with HTTPS, so its login cookie is safe. Hosts like Heroku give you one.

- **Inside a host:** call `add_web_routes(app)` on the host's own `aiohttp` app, as above. The site is at `/turbine-tech-assist` on the host's address.
- **On its own:** set `PORT` and `python -m turbine_tech_assist` serves the website on that port as well as running the bot. Heroku sets `PORT` for you. The site is at `/turbine-tech-assist`, and `/` goes there.
- **Behind a proxy:** the site reads `X-Forwarded-Proto` to tell it's on HTTPS, so its login cookie is only sent over HTTPS. Heroku and most proxies set it.

Then set `WEBSITE_URL` to the site's full address, such as `https://example.com/turbine-tech-assist`. The bot's main menu gets **🌐 Open Website**, a link to it.

## Release notes for users

A release can come with a short, plain-language *What's new* note in [`whats_new.py`](src/turbine_tech_assist/whats_new.py). The first time the bot starts on that version, it sends the note to the alerts chat with **📢 Send to Everyone** and **❌ Skip**; nothing reaches users until the owner taps Send, and it can only be sent once. The bot doesn't offer it in test mode, or when it has no approved users yet.

## Create your Telegram bot

Every copy of the bot needs its own bot account. A token can only be used by one running bot at a time, so two copies sharing one token get "Conflict" errors.

1. In Telegram, open [@BotFather](https://t.me/BotFather) and send `/newbot`.
2. Give it a display name, for example `Site Turbine Tech Assist`.
3. Give it a username. It must be unique and end in `bot`, for example `site_turbine_tech_assist_bot`.
4. BotFather replies with a token that looks like `123456789:AAH...`. Put it in `BOT_TOKEN`.

The token is a password: anyone who has it controls the bot. Never commit it or paste it in an issue. If it leaks, send `/revoke` to BotFather to get a new one.

### Your Telegram user ID

The owner is set by user ID, not username. Message [@userinfobot](https://t.me/userinfobot) and it replies with your ID, a number like `123456789`. Put it in `OWNER_ID`.

### An alerts group or channel

Notifications go to the owner's private chat unless you set `ALERTS_CHAT_ID`. To send them to a group or channel instead:

1. Add the bot to the group. For a channel, add it as an admin that can post messages; it can't post in a channel otherwise.
2. Find the chat's ID. With the bot stopped, open `https://api.telegram.org/bot<your token>/getUpdates` in a browser and look for `"chat":{"id":-100...` from adding the bot. If the list is empty, remove the bot and add it again, then reload.
3. Put the ID, including the minus sign, in `ALERTS_CHAT_ID`.

Everything the bot reports goes there, including the old text of edits, files waiting to be saved and the owner's buttons (**↩️ Undo**, **✅ Delete**, **💾 Save**, **📢 Send to Everyone**). Anyone in the chat can see them, but only the owner can press those buttons. Use a chat only you, or you and people you trust, can see.

If the host's own bot is also in that group or channel, it receives Turbine Tech Assist's alerts and edits as updates too. Make sure it ignores channel posts and edited channel posts (`~filters.UpdateType.CHANNEL_POSTS` in python-telegram-bot).

## Run it yourself

You need Python 3.12+, a MySQL database and your own test bot ([Create your Telegram bot](#create-your-telegram-bot)). Your copy uses its own bot and database, so it never touches anyone else's.

Any MySQL works (a local install, or a free hosted one such as JawsDB). The `docker run` line below is the quickest way if you have [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed; skip it otherwise.

```bash
git clone https://github.com/Adz1DoubleD/turbine-tech-assist
cd turbine-tech-assist
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -e ".[dev]"

docker run -d --name ts-db -p 3306:3306 -e MYSQL_ROOT_PASSWORD=dev -e MYSQL_DATABASE=ts mysql:8

cp .env.example .env               # Windows: copy .env.example .env
```

In `.env`, set these three (the bot refuses to start and lists any that are missing):
- `BOT_TOKEN`: your test bot's token from [@BotFather](#create-your-telegram-bot).
- `OWNER_ID`: your [Telegram user ID](#your-telegram-user-id).
- `DB_URL`: your MySQL database.

Everything else is optional. Access requests and change notices go to `ALERTS_CHAT_ID`, or to the owner when it isn't set. Then:

```bash
python -m turbine_tech_assist
```

Open your test bot in Telegram and send `/start`. As the owner you get the admin panel. Tables are created on first start, and a new database starts empty: no content, IO boards or turbines. Add fault codes, spare parts and content from **Admin Panel → ➕ Add Fault Code / ➕ Add Spare Part / 📋 Edit Content**. Stop with Ctrl+C.

## Development

```bash
pip install -e ".[dev]"
pre-commit run --all-files
pytest
```

CI fails if any document, image or spreadsheet file is committed, or if the package imports anything from a host application. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to make a change.

## Licence

[MIT](LICENSE). The licence covers the code only; site content supplied by a host is not part of this repository.
