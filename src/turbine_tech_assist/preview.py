"""Try the website on a copy of the live database with
`python -m turbine_tech_assist.preview`."""

import argparse
import asyncio
import os
import re
import secrets
import socket
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import aiomysql
from aiohttp import web
from dotenv import find_dotenv, load_dotenv

from turbine_tech_assist import (
    add_web_routes,
    start_turbine_tech_assist,
    stop_turbine_tech_assist,
)

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m turbine_tech_assist.preview",
        description="Copy the live database to a local one and run the website on "
        "it in test mode: no emails, no file storage, nothing changes on live.",
    )
    parser.add_argument("--prefix", default="", help="settings prefix, if any")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--wifi", action="store_true", help="let phones on your Wi-Fi open it"
    )
    parser.add_argument(
        "--no-copy", action="store_true", help="use the copy made last time"
    )
    args = parser.parse_args(argv)
    load_dotenv(find_dotenv(usecwd=True))
    prefix = args.prefix
    source = os.environ.get(f"{prefix}PREVIEW_SOURCE_DB_URL") or os.environ.get(
        f"{prefix}DB_URL"
    )
    target = os.environ.get(f"{prefix}PREVIEW_DB_URL")
    if not (source and target):
        print(
            f"❌ Set {prefix}PREVIEW_DB_URL to a database on this computer, and "
            f"{prefix}DB_URL (or {prefix}PREVIEW_SOURCE_DB_URL) to the live one."
        )
        return 1
    live, copy = urlparse(source), urlparse(target)
    name = copy.path[1:]
    if copy.hostname not in LOCAL_HOSTS:
        print(f"❌ {prefix}PREVIEW_DB_URL must be on this computer (localhost).")
        return 1
    if not re.fullmatch(r"\w+", name):
        print(f"❌ {prefix}PREVIEW_DB_URL needs a database name, like /preview.")
        return 1
    if (live.hostname, live.port or 3306, live.path[1:]) == (
        copy.hostname,
        copy.port or 3306,
        name,
    ):
        print("❌ The preview database can't be the live one.")
        return 1

    if not args.no_copy:
        reader = await aiomysql.connect(
            host=live.hostname,
            user=live.username,
            password=live.password,
            port=live.port or 3306,
            db=live.path[1:],
            charset="utf8mb4",
        )
        writer = await aiomysql.connect(
            host=copy.hostname,
            user=copy.username,
            password=copy.password,
            port=copy.port or 3306,
            charset="utf8mb4",
        )
        try:
            async with reader.cursor() as read, writer.cursor() as write:
                await read.execute("SET SESSION TRANSACTION READ ONLY")
                await write.execute(f"DROP DATABASE IF EXISTS `{name}`")
                await write.execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")
                await write.execute(f"USE `{name}`")
                await write.execute("SET FOREIGN_KEY_CHECKS = 0")
                await read.execute("SHOW TABLES")
                for (table,) in await read.fetchall():
                    await read.execute(f"SHOW CREATE TABLE `{table}`")
                    await write.execute((await read.fetchone())[1])
                    await read.execute(f"SELECT * FROM `{table}`")
                    rows = await read.fetchall()
                    if rows:
                        columns = ", ".join(f"`{c[0]}`" for c in read.description)
                        marks = ", ".join(["%s"] * len(read.description))
                        await write.executemany(
                            f"INSERT INTO `{table}` ({columns}) VALUES ({marks})", rows
                        )
                    print(f"📋 {table}: {len(rows)} rows")
                await write.execute("SET FOREIGN_KEY_CHECKS = 1")
            await writer.commit()
        finally:
            reader.close()
            writer.close()

    host = "127.0.0.1"
    address = "localhost"
    if args.wifi:
        host = "0.0.0.0"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 80))
            address = probe.getsockname()[0]
    site_url = f"http://{address}:{args.port}/turbine-tech-assist"
    try:
        await start_turbine_tech_assist(
            prefix,
            db_url=target,
            test_mode=True,
            secret_key=os.environ.get(f"{prefix}SECRET_KEY") or secrets.token_hex(32),
            website_url=site_url,
            smtp_user="",
            smtp_password="",
            smtp_from="",
            r2_account_id="",
            r2_access_key_id="",
            r2_secret_access_key="",
            r2_bucket="",
            files_dir=Path(tempfile.mkdtemp(prefix="turbine-preview-")),
        )
    except ValueError as e:
        print(f"❌ {e}. Add them to .env (see .env.example).")
        return 1
    app = web.Application()
    add_web_routes(app)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, host, args.port).start()
    print(f"👀 Preview running: {site_url}")
    print("   Test mode: emails print here, files aren't stored, live isn't touched.")
    if args.wifi:
        print(
            "   For no-signal pages on a phone: open chrome://flags, enable "
            f"'Insecure origins treated as secure' and add http://{address}:{args.port}"
            "\n   (Install needs https, so try it on the live site.)"
        )
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
        await stop_turbine_tech_assist()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        pass
