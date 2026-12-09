import logging
import os
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import turbine_tech_assist
from turbine_tech_assist.settings import SETTINGS


@pytest.fixture
def fake_app(monkeypatch):
    app = MagicMock()
    app.bot_data = {}
    app.initialize = AsyncMock()
    app.start = AsyncMock()
    app.stop = AsyncMock()
    app.shutdown = AsyncMock()
    app.updater.start_polling = AsyncMock()
    app.updater.stop = AsyncMock()
    builder = MagicMock()
    builder.token.return_value.build.return_value = app
    monkeypatch.setattr(turbine_tech_assist.Application, "builder", lambda: builder)
    monkeypatch.setattr(turbine_tech_assist, "close_db", AsyncMock())
    monkeypatch.setattr(turbine_tech_assist, "application", None)
    monkeypatch.setattr(SETTINGS, "owner_id", "42")
    monkeypatch.setattr(SETTINGS, "db_url", None)
    monkeypatch.setattr(SETTINGS, "env_prefix", "")
    monkeypatch.setenv("DB_URL", "mysql://u:p@db-host:3306/ts")
    monkeypatch.setenv("TURBINE_TECH_ASSIST_DB_URL", "mysql://u:p@db-host:3306/ts")
    app.builder = builder
    return app


@pytest.mark.asyncio
async def test_start_refuses_without_required_settings(monkeypatch, fake_app):
    monkeypatch.setattr(SETTINGS, "token", None)
    monkeypatch.setattr(SETTINGS, "owner_id", None)
    monkeypatch.delenv("DB_URL")
    monkeypatch.delenv("TURBINE_TECH_ASSIST_DB_URL")
    monkeypatch.delenv("JAWSDB_URL", raising=False)
    for var in ("TURBINE_TECH_ASSIST_BOT_TOKEN", "TURBINE_TECH_ASSIST_OWNER_ID"):
        monkeypatch.delenv(var, raising=False)

    with pytest.raises(ValueError) as error:
        await turbine_tech_assist.start_turbine_tech_assist_bot()

    assert str(error.value) == (
        "Turbine Tech Assist needs these settings: BOT_TOKEN, OWNER_ID, DB_URL"
    )

    with pytest.raises(ValueError) as error:
        await turbine_tech_assist.start_turbine_tech_assist_bot(share_with=MagicMock())

    assert str(error.value) == (
        "Turbine Tech Assist needs these settings: TURBINE_TECH_ASSIST_BOT_TOKEN, "
        "TURBINE_TECH_ASSIST_OWNER_ID, TURBINE_TECH_ASSIST_DB_URL"
    )
    fake_app.builder.token.assert_not_called()


@pytest.mark.asyncio
async def test_host_database_url_does_not_count(monkeypatch, fake_app):
    init = AsyncMock()
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", init)
    monkeypatch.delenv("DB_URL")
    monkeypatch.delenv("TURBINE_TECH_ASSIST_DB_URL")
    monkeypatch.setenv("JAWSDB_URL", "mysql://u:p@main-host:3306/main")

    with pytest.raises(ValueError, match="DB_URL"):
        await turbine_tech_assist.start_turbine_tech_assist_bot()

    init.assert_not_awaited()
    fake_app.builder.token.assert_not_called()


@pytest.mark.asyncio
async def test_alerts_go_to_owner_when_unset(monkeypatch, fake_app):
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())
    monkeypatch.setattr(SETTINGS, "alerts_chat_id", None)
    monkeypatch.delenv("TURBINE_TECH_ASSIST_ALERTS_CHAT_ID", raising=False)

    await turbine_tech_assist.start_turbine_tech_assist_bot()

    assert SETTINGS.alerts_chat_id == "42"


@pytest.mark.asyncio
async def test_alerts_chat_kept_when_set(monkeypatch, fake_app):
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())

    await turbine_tech_assist.start_turbine_tech_assist_bot(alerts_chat_id="-100")

    assert SETTINGS.alerts_chat_id == "-100"


@pytest.mark.asyncio
async def test_standalone_prints_missing_settings_without_traceback(
    monkeypatch, capsys
):
    import turbine_tech_assist.__main__ as standalone

    monkeypatch.setattr(standalone, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(standalone.sentry_sdk, "init", lambda **kwargs: None)
    monkeypatch.setattr(
        standalone,
        "start_turbine_tech_assist_bot",
        AsyncMock(
            side_effect=ValueError("Turbine Tech Assist needs these settings: X")
        ),
    )
    stop = AsyncMock()
    monkeypatch.setattr(standalone, "stop_turbine_tech_assist_bot", stop)

    await standalone.main()

    out = capsys.readouterr().out
    assert "❌ Turbine Tech Assist needs these settings: X. Add them to .env" in out
    stop.assert_not_awaited()


@pytest.mark.asyncio
async def test_start_loads_its_own_data_and_shares_it(monkeypatch, fake_app):
    async def load(app):
        app.bot_data["codes"] = {"E1": {}}

    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", load)
    host = SimpleNamespace(bot_data={})

    app = await turbine_tech_assist.start_turbine_tech_assist_bot(
        share_with=host, name="Site"
    )

    assert app is fake_app
    assert app.bot_data["is_turbine_tech_assist"] is True
    assert host.bot_data["codes"] is app.bot_data["codes"] == {"E1": {}}
    assert (
        host.bot_data["turbine_tech_assist_approved"]
        is app.bot_data["turbine_tech_assist_approved"]
    )
    assert "is_turbine_tech_assist" not in host.bot_data
    assert SETTINGS.name == "Site"
    fake_app.updater.start_polling.assert_awaited_once()


@pytest.mark.asyncio
async def test_start_without_host_fills_defaults_when_db_fails(monkeypatch, fake_app):
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())

    app = await turbine_tech_assist.start_turbine_tech_assist_bot()

    assert app.bot_data["codes"] == {}
    assert app.bot_data["parts"] == []
    assert app.bot_data["turbine_tech_assist_approved"] == set()


@pytest.mark.asyncio
async def test_a_failed_update_note_does_not_stop_the_bot(monkeypatch, fake_app):
    from turbine_tech_assist.blocks.admin import broadcast

    reported = MagicMock()
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())
    monkeypatch.setattr(
        broadcast, "offer_update_note", AsyncMock(side_effect=RuntimeError("down"))
    )
    monkeypatch.setattr(turbine_tech_assist.sentry_sdk, "capture_exception", reported)

    app = await turbine_tech_assist.start_turbine_tech_assist_bot()

    assert app is fake_app
    assert str(reported.call_args.args[0]) == "down"
    fake_app.updater.start_polling.assert_awaited_once()


@pytest.mark.asyncio
async def test_stop_shuts_down_and_closes_db(monkeypatch, fake_app):
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())
    await turbine_tech_assist.start_turbine_tech_assist_bot()
    fake_app.updater.running = True
    fake_app.running = True
    fake_app._initialized = True

    await turbine_tech_assist.stop_turbine_tech_assist_bot()

    fake_app.updater.stop.assert_awaited_once()
    fake_app.stop.assert_awaited_once()
    fake_app.shutdown.assert_awaited_once()
    turbine_tech_assist.close_db.assert_awaited_once()
    assert turbine_tech_assist.application is None


@pytest.mark.asyncio
async def test_stop_before_start_only_closes_db(fake_app):
    await turbine_tech_assist.stop_turbine_tech_assist_bot()

    turbine_tech_assist.close_db.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["channel_post", "edited_channel_post"])
async def test_channel_posts_reach_no_message_handler(monkeypatch, fake_app, kind):
    from datetime import datetime

    from telegram import Chat, Message, Update
    from telegram.ext import MessageHandler

    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())
    await turbine_tech_assist.start_turbine_tech_assist_bot()
    post = Message(
        message_id=1,
        date=datetime.now(),
        chat=Chat(id=-100, type=Chat.CHANNEL),
        text="📝 Content Suggestion",
    )
    update = Update(update_id=1, **{kind: post})

    handlers = [
        c.args[0]
        for c in fake_app.add_handler.call_args_list
        if isinstance(c.args[0], MessageHandler)
    ]
    assert len(handlers) == 2
    assert not any(h.check_update(update) for h in handlers)


def test_importing_changes_nothing_in_the_host():
    code = (
        "import logging, os; "
        "import turbine_tech_assist; "
        "print(os.environ.get('PTB_TIMEDELTA'), "
        "len(logging.getLogger('telegram').filters), "
        "len(logging.getLogger('httpx').filters))"
    )
    env = {k: v for k, v in os.environ.items() if k != "PTB_TIMEDELTA"}
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=env
    )

    assert out.stdout.split() == ["None", "0", "0"], out.stderr


@pytest.mark.asyncio
async def test_start_adds_noise_filters(monkeypatch, fake_app):
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())
    for name in ("telegram", "httpx"):
        monkeypatch.setattr(logging.getLogger(name), "filters", [])

    await turbine_tech_assist.start_turbine_tech_assist_bot()

    for name in ("telegram", "httpx"):
        assert turbine_tech_assist.error_handler_noise_filter in (
            logging.getLogger(name).filters
        )


@pytest.mark.asyncio
async def test_host_shares_every_piece_of_data_the_package_uses(monkeypatch, fake_app):
    import re
    from pathlib import Path

    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())
    host = SimpleNamespace(bot_data={})
    source = "".join(
        p.read_text(encoding="utf-8")
        for p in Path(turbine_tech_assist.__file__).parent.rglob("*.py")
    )
    used = set(re.findall(r'bot_data(?:\.\w+\()?\[?"(\w+)"', source))
    used |= {
        f"pending_{kind}_requests"
        for kind in ("access", "admin")
        if "pending_{kind}_requests" in source
    }

    await turbine_tech_assist.start_turbine_tech_assist_bot(share_with=host)

    assert used - {"is_turbine_tech_assist"} <= set(host.bot_data)
    for key in host.bot_data:
        assert host.bot_data[key] is fake_app.bot_data[key]


def test_hosts_can_import_the_public_api():
    for name in turbine_tech_assist.__all__:
        assert callable(getattr(turbine_tech_assist, name)), name
    assert {"weather_block", "get_windquest_service"} <= set(
        turbine_tech_assist.__all__
    )


@pytest.mark.asyncio
async def test_turbine_tech_assist_block_is_the_main_menu(monkeypatch):
    from turbine_tech_assist import blocks

    home = {"text": "home", "reply_markup": None}
    monkeypatch.setattr(blocks, "handle_block", AsyncMock(return_value=home))
    monkeypatch.setattr(turbine_tech_assist, "handle_block", blocks.handle_block)

    assert await turbine_tech_assist.turbine_tech_assist_block("ctx") == home
    assert "handle_block" not in turbine_tech_assist.__all__


@pytest.mark.asyncio
@pytest.mark.parametrize("port", ["0", None], ids=["port-set", "no-port"])
async def test_standalone_serves_the_website_when_a_port_is_set(
    monkeypatch, capsys, port
):
    import turbine_tech_assist.__main__ as standalone

    class Done:
        async def wait(self):
            return None

    monkeypatch.setattr(standalone, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(standalone.sentry_sdk, "init", lambda **kwargs: None)
    monkeypatch.setattr(standalone, "start_turbine_tech_assist_bot", AsyncMock())
    stop = AsyncMock()
    monkeypatch.setattr(standalone, "stop_turbine_tech_assist_bot", stop)
    monkeypatch.setattr(standalone.asyncio, "Event", Done)
    if port is None:
        monkeypatch.delenv("PORT", raising=False)
    else:
        monkeypatch.setenv("PORT", port)

    await standalone.main()

    assert ("🌐 Website running" in capsys.readouterr().out) is (port is not None)
    stop.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("moved", [False, True])
async def test_moved_mode_swaps_every_handler_for_the_website_link(
    monkeypatch, fake_app, moved
):
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())
    offer = AsyncMock()
    monkeypatch.setattr(turbine_tech_assist.admin_broadcast, "offer_update_note", offer)

    await turbine_tech_assist.start_turbine_tech_assist_bot(
        moved="true" if moved else ""
    )

    callbacks = [c.args[0].callback for c in fake_app.add_handler.call_args_list]
    if moved:
        assert callbacks == [turbine_tech_assist._moved_handler] * 2
        offer.assert_not_awaited()
    else:
        assert turbine_tech_assist._moved_handler not in callbacks
        offer.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("pressed", [True, False], ids=["button", "message"])
async def test_once_moved_everything_gets_the_website_link(monkeypatch, pressed):
    monkeypatch.setattr(SETTINGS, "moved", "1")
    monkeypatch.setattr(SETTINGS, "website_url", "https://site.test/tta/")
    query = MagicMock(answer=AsyncMock(), edit_message_text=AsyncMock())
    message = MagicMock(reply_text=AsyncMock())
    update = SimpleNamespace(
        callback_query=query if pressed else None, effective_message=message
    )

    await turbine_tech_assist._moved_handler(update, SimpleNamespace())

    sent = query.edit_message_text if pressed else message.reply_text
    text = sent.await_args.args[0]
    markup = sent.await_args.kwargs["reply_markup"]
    assert "has moved to the website" in text
    assert "https://site.test/tta" in text
    assert markup.inline_keyboard[0][0].url == "https://site.test/tta"
    if pressed:
        message.reply_text.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_host_menu_points_to_the_website_once_moved(monkeypatch):
    monkeypatch.setattr(SETTINGS, "moved", "true")
    monkeypatch.setattr(SETTINGS, "website_url", "https://site.test/tta")

    block = await turbine_tech_assist.turbine_tech_assist_block(SimpleNamespace())

    assert block["text"].startswith("🌐 *")
    assert block["reply_markup"].inline_keyboard[0][0].text == "🌐 Open Website"
