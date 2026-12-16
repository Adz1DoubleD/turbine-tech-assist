# Contributing

Thanks for helping. To get a copy running, follow [Run it yourself](README.md#run-it-yourself) in the README. Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).

## Making a change

1. [Fork the repository](https://github.com/Adz1DoubleD/turbine-tech-assist/fork) and create a branch from `main` in your fork (with write access, branch here instead).
2. Make your change, with tests for anything that changes behaviour.
3. Run the checks before pushing:
   ```bash
   pre-commit run --all-files
   mypy src
   pytest
   ```
4. Start each commit message with a type, which decides the next version:
   - `fix: ...` for a bug fix (1.0.0 → 1.0.1)
   - `feat: ...` for something new (1.0.0 → 1.1.0)
   - `feat!: ...` or `fix!: ...` for a change hosts must act on (1.0.0 → 2.0.0)
   - `docs:`, `test:`, `ci:`, `chore:` or `refactor:` for anything that doesn't need a release
5. Open a pull request to this repository saying what changed and why. CI runs the same checks and must pass before merging.

This repository is where changes come together and releases are made. Sites that run their own copy install the released package, or run a fork and pull in new releases from here.

Tests mock the database and email, so they need no `.env`, network or MySQL.

## Try it on real data

To see a change with your live data, on your computer or your phone, without touching the live site:

1. Add a local MySQL database to `.env` for the copy (it must be on this computer):
   ```
   PREVIEW_DB_URL=mysql://root:dev@localhost:3306/preview
   ```
   The copy is made from `DB_URL`. If your `.env` `DB_URL` isn't the live database, put the live one in `PREVIEW_SOURCE_DB_URL` instead. It also needs `OWNER_EMAIL`, like a normal start.
2. Run:
   ```bash
   python -m turbine_tech_assist.preview
   ```
   It copies the live database into the local one (live is only read), then runs the website on it at `http://localhost:8765/turbine-tech-assist`. Log in with your normal email and password.

The preview always runs in test mode: emails are printed instead of sent, uploads go to a temporary folder and nothing is written to file storage or the live database. Photos and PDFs from file storage don't open in it for the same reason. Without `SECRET_KEY` in `.env` it makes a new one each run, so you log in again after every restart.

- `--wifi` lets phones on your Wi-Fi open it; it prints the address to use. On Windows, allow Python on **Private networks** if the firewall asks, or the phone can't reach it. For pages to keep working with no signal on an Android phone, open `chrome://flags` in Chrome, enable **Insecure origins treated as secure** and add the printed address. Installing it as an app needs an `https` address, so try **Install** on the live site instead.
- `--no-copy` skips the copy and uses the one made last time.
- `--prefix` reads settings with a prefix, such as `--prefix TURBINE_TECH_ASSIST_` when it's hosted in another app.
- `--port` picks a different port (default 8765).

The copy holds real people's emails and hashed passwords, so keep it on your own computer.

## Feature or content?

Before writing a new page, check which kind it is:

- **A feature** makes the site do something new: a search, an export, a new admin page. That's code, and a pull request is welcome.
- **Content** shows information: a new Library page, a document, a photo, a torque table, a procedure. Content belongs to whoever hosts the site: page text lives in their database and documents in their file storage, never in this repo. Don't open a pull request for it; ask an admin of the site you use to add it.

If a test needs example data, add made-up entries to `tests/example_content.py`.

## Actions and pages

Anything that changes data has its rules in `src/turbine_tech_assist/actions/`: checking what was typed, saving it, keeping the loaded data (`DATA` in `store.py`) and edit history up to date, adding the notifications, and asking the owner before a delete. The website's pages call those functions and only deal with how things look. Add a new rule there first, test it, then call it from a page.

Everything loaded from the database at start lives in `DATA` in `src/turbine_tech_assist/store.py`, one typed field per kind of thing. Read it from there, save changes to the database first, then update `DATA` to match. Settings stay in `settings.py`.

Every page that changes something uses `form()` from `core.py`, so it carries the anti-forgery token, and admin-only pages are wrapped in `admins_only`. Changes that remove access or delete data ask for confirmation first. Lay pages out for phones first, and check them at phone width.

## Rules for this repo

- **No site content in the repo.** Fault codes, parts, turbine positions, cable routes, IO board pin-outs, documents and photos live in the database and file storage, never in git. CI rejects documents, images, spreadsheets and data files (`.json`, `.sql`, `.txt`, `.csv`, database files). Use made-up data in tests and in `tests/example_content.py`; tests check that it stays small and uses placeholder names and documentation-only IP addresses.
- **No imports from a host application.** The package must work on its own; a test fails if it imports `bot`, `config`, `services`, `media` or `main`.
- **Errors go to Sentry**, never into an email or a page. Only catch an exception where there is a real fallback, and report it there with `sentry_sdk.capture_exception` (or `logging.exception("…")` when a message helps; the host's Sentry turns it into an event). Don't `print` a failure: only the server log would know.
- **An outside service having a bad moment isn't a bug.** When email, R2, a push service or EMODnet times out, can't be reached, is rate-limited (429) or answers 5xx, catch those exception types by name and log one `logging.warning` line naming the service, keeping the same fallback; that's a breadcrumb in Sentry, not an event. Everything else (our own `KeyError`s, parsing, database errors, a refused email login, a push service saying our key is wrong) still goes to `sentry_sdk.capture_exception`. A phone whose push address has gone (404/410) is normal: it's forgotten, not reported.
- **Settings come from `settings.py`.** A new setting gets a default in `SETTINGS`, an environment variable in `ENV_VARS`, a row in the README table and a line in `.env.example`.

## Code style

- Ruff handles linting and formatting (`pre-commit` runs it, installing its own copy, so it works without the virtual environment active). mypy checks types in CI; run `mypy src` before pushing. Keep `target-version` at `py312`, the oldest Python the package supports.
- Every function has type hints. Every file starts with a one-line docstring saying what it's for, and the public functions in `__all__` have a short docstring. Other code has no comments; explain the why in the pull request.
- A leading `_` marks a function used only inside its own file. Public functions come first, then the `_` helpers.
- The package lives in `src/turbine_tech_assist/`, and the tests in `tests/` follow the same folders.
- Keep logic inline where it is used rather than adding small helper functions.
- Files stay under 600 lines (`pre-commit` checks this).

## Releases

Releases are prepared by [release-please](https://github.com/googleapis/release-please):

1. Every merge to `main` updates a "chore(main): release X.Y.Z" pull request. It works out the next version from the commit types since the last release, bumps `version` in `pyproject.toml` and writes `CHANGELOG.md`.
2. When it's time to release, the maintainer merges that pull request once CI passes. release-please opens it as the repo's release GitHub App (`RELEASE_APP_CLIENT_ID` and `RELEASE_APP_PRIVATE_KEY` secrets), so CI runs on it like any other pull request.
3. The merge tags `vX.Y.Z` and creates the GitHub release. The tag then runs the tests, builds, and waits for the maintainer to approve the `pypi` deployment before uploading to [PyPI](https://pypi.org/project/turbine-tech-assist/).

A version number can only be published once. Pushing a `vX.Y.Z` tag by hand also publishes, as long as it matches `version`. Hosts pin a version, so nothing reaches a live site until a host moves to the new release.
