# turbine-tech-assist

A website for wind turbine technicians: search fault codes, spare parts and Task Lists, look up turbine serials and IO board pin-outs, check the work weather, and browse reference content (text, documents, photos). People sign up with their email; admins add and edit codes, parts and content.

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

It serves the website on `PORT` (default 8080) at `/turbine-tech-assist`, and `/` goes there. Standalone also uses `FILES_DIR` (default `media`) and `SENTRY_DSN` (Sentry is off when unset).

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
add_web_routes(
    app
)  # the site is at /turbine-tech-assist; pass prefix= for another path
...
await stop_turbine_tech_assist()
```

`start_turbine_tech_assist` connects to the database, creates any missing tables and loads everything. It refuses to start, listing what's missing, without `DB_URL`, `SECRET_KEY`, and `OWNER_EMAIL` or `OWNER_ID`.

## Settings

Settings are read from the environment, with an optional prefix (the first argument to `start_turbine_tech_assist`, such as `TURBINE_TECH_ASSIST_` inside a host so the names never clash with the host's own). Any keyword passed to `start_turbine_tech_assist()` overrides the environment.

| Setting | Environment variable | Purpose |
|---|---|---|
| `db_url` | `DB_URL` | MySQL database, e.g. `mysql://user:pass@host:3306/db`. Required |
| `secret_key` | `SECRET_KEY` | A long random string that signs logins and email links. Required; changing it logs everyone out |
| `owner_email` | `OWNER_EMAIL` | The owner's email. Whoever signs up and confirms it becomes the owner |
| `owner_id` | `OWNER_ID` | The owner's user ID, instead of `OWNER_EMAIL` |
| `name` | `SITE_NAME` | Shown on pages and in emails. Default `Turbine Tech Assist` |
| `allowed_email_domains` | `ALLOWED_EMAIL_DOMAINS` | Work email domains, such as `example.com` (several separated by commas; subdomains count). Only these can create an account. Unset: any email can |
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

## Accounts

**Create an account** asks for a name, email and password, then emails a link to confirm the email (valid 48 hours). Confirming it gives access straight away, with no one to approve. With `ALLOWED_EMAIL_DOMAINS` set, only those work emails can sign up. The owner can remove anyone's access on the Users page, and confirming again doesn't bring it back.

**Forgot your password?** emails a link to choose a new one (valid 1 hour, works once). Five wrong passwords lock an account for 15 minutes. Passwords are stored with scrypt in the `accounts` table.

Access is checked on every page, so someone who loses access loses the site straight away. A login lasts 30 days, in a signed cookie, and every form carries a token so other sites can't submit it.

## Who can change what

The same rules cover fault codes, spare parts, Task Lists and content:

| | Owner | Admin | User |
|---|---|---|---|
| View | ✅ | ✅ | ✅ |
| Add | ✅ | ✅ Live at once | ❌ |
| Edit | ✅ | ✅ Live at once; the owner's alert email has an **Undo** link | ❌ |
| Delete | ✅ | Asks the owner by email; the owner decides on the **Requests** page | ❌ |

Undo only works while the item still has the text the admin saved; if it's been changed again since, the site says so. Users can ask for admin rights from **Settings**, and send the admins **Feedback**.

## Email

Emails go to the owner and admins when something is added, edited or deleted, and when someone asks to delete something or wants admin rights. Each admin chooses which kinds they get in **Settings**; other users can turn the same change emails on there, and anyone can turn on emails about new features. Everyone gets emails about their own account: confirming the email, a new password, being made an admin or losing access.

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

To check it works, use **Forgot your password?** on the login page with your own email. If nothing arrives, the reason (such as a refused login) goes to Sentry.

## Photos and PDFs

Photos and PDFs on content pages are served only to people who are logged in. With [Cloudflare R2](https://developers.cloudflare.com/r2/) set up, a new file goes straight into R2 and is on the site at once; the site reads files from R2 and falls back to `files_dir`. Make a private bucket and an API token with **Object Read & Write** on it, and set the four `R2_` settings. Without R2, new files are saved in `files_dir`.

Files are stored at paths like `pdf/Torque Chart.pdf`, the same in R2 and `files_dir`, so existing files can be copied across as they are. Only the owner can replace or remove a file.

## Database

MySQL, via `DB_URL`. Tables are created on first start: `codes`, `parts`, `users`, `accounts`, `content` and `attachments` (the content), `io_boards`, `wtgs` (turbine serials and IPs), `task_lists`, `requests` (admin requests waiting for the owner), `delete_requests` and `email_muted` (which change emails each admin has turned off).

Each spare part has a unique `part_no`, an optional `stock_no` and `location`, and a description. Search finds a part by either number, its location or its description.

## Content

Turbines live in `wtgs`, IO board pin-outs in `io_boards`, and Task Lists in `task_lists`. Their pages only appear once there's at least one. Admins add and delete single Task Lists on the Task Lists page; a number that's already used is refused, never overwritten.

Content lives in the `content` table, one row per page or folder, with photos and PDFs in `attachments`. Admins add pages and folders from **Admin** → **Add Entry** → **Content**, and edit or delete them from each page. A folder can only be deleted once it's empty. Titles are up to 60 characters and must differ from the others in the same folder. Page text can use `*bold*`, `_italic_`, `` `code` `` and `[links](https://…)`.

### Importing turbines, IO boards and Task Lists

The owner keeps these up to date with a CSV file on the **Import** page. To start from what's there now, use **Export**, edit the file in a spreadsheet, and upload it back, saved as *CSV UTF-8*. The site checks every row first and lists any problems with their row numbers, then shows how many are new, changed and removed before you confirm. An import replaces the whole list, so anything not in the file is removed.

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
| `board` | The board's short ID: letters, numbers or `_`, e.g. `io1` |
| `board_name` | Name on the board's page |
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

### Backups

Content lives only in the database, so keep a copy: **Export → Everything (ZIP)** (owner only) downloads one ZIP with a CSV each for content, IO boards, turbines, Task Lists, fault codes and spare parts. The turbine, IO board and Task List files are in the import format. Photos and PDFs aren't in it; they're in R2 or `files_dir`, listed in `content.csv`.

## Hosting

The site needs a public address with HTTPS, so its login cookie is safe. Hosts like Heroku give you one.

- **Inside a host:** call `add_web_routes(app)` on the host's own `aiohttp` app, as above.
- **On its own:** `python -m turbine_tech_assist` serves it on `PORT`. Heroku sets `PORT` for you.
- **Behind a proxy:** the site reads `X-Forwarded-Proto` to tell it's on HTTPS, so its login cookie is only sent over HTTPS. Heroku and most proxies set it.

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
