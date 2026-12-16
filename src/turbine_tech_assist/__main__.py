"""Run the Turbine Tech Assist website on its own with `python -m turbine_tech_assist`."""

import asyncio
import os
from importlib.metadata import version
from pathlib import Path

import sentry_sdk
from aiohttp import web
from dotenv import find_dotenv, load_dotenv
from sentry_sdk.integrations.asyncio import AsyncioIntegration

from turbine_tech_assist import (
    add_web_routes,
    start_turbine_tech_assist,
    stop_turbine_tech_assist,
)


async def main() -> None:
    load_dotenv(find_dotenv(usecwd=True))
    sentry_sdk.init(
        dsn=os.environ.get("SENTRY_DSN"),
        release=f"turbine-tech-assist@{version('turbine-tech-assist')}",
        integrations=[AsyncioIntegration()],
    )
    try:
        await start_turbine_tech_assist(
            files_dir=Path(os.environ.get("FILES_DIR") or "media"),
        )
    except ValueError as e:
        print(f"❌ {e}. Add them to .env (see .env.example).")
        return
    app = web.Application()
    add_web_routes(app)

    async def to_site(request: web.Request) -> web.Response:
        raise web.HTTPFound("/turbine-tech-assist/")

    app.router.add_get("/", to_site)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT") or 8080)
    await web.TCPSite(runner, "0.0.0.0", port).start()
    print(f"🌐 Website running on port {port}")
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
        await stop_turbine_tech_assist()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
