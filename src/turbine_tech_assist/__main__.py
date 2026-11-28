"""Run the Turbine Tech Assist on its own with `python -m turbine_tech_assist`."""

import asyncio
import os
from pathlib import Path

import sentry_sdk
from aiohttp import web
from dotenv import find_dotenv, load_dotenv

from turbine_tech_assist import (
    add_web_routes,
    start_turbine_tech_assist_bot,
    stop_turbine_tech_assist_bot,
)


async def main() -> None:
    load_dotenv(find_dotenv(usecwd=True))
    sentry_sdk.init(dsn=os.environ.get("SENTRY_DSN"))
    try:
        await start_turbine_tech_assist_bot(
            files_dir=Path(os.environ.get("FILES_DIR") or "media"),
        )
    except ValueError as e:
        print(f"❌ {e}. Add them to .env (see .env.example).")
        return
    runner = None
    if os.environ.get("PORT"):
        app = web.Application()
        add_web_routes(app)

        async def to_site(request: web.Request) -> web.Response:
            raise web.HTTPFound("/turbine-tech-assist/")

        app.router.add_get("/", to_site)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", int(os.environ["PORT"])).start()
        print(f"🌐 Website running on port {os.environ['PORT']}")
    try:
        await asyncio.Event().wait()
    finally:
        if runner is not None:
            await runner.cleanup()
        await stop_turbine_tech_assist_bot()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
