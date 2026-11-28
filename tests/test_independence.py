import ast
import pathlib
from types import SimpleNamespace

import pytest

import turbine_tech_assist
from turbine_tech_assist.blocks import handle_block
from turbine_tech_assist.settings import SETTINGS, setup

PACKAGE = pathlib.Path(turbine_tech_assist.__file__).parent
MAIN_BOT_MODULES = {"bot", "config", "services", "media", "main"}


def outside_imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        else:
            continue
        for name in names:
            if name.split(".")[0] in MAIN_BOT_MODULES:
                yield f"{path.relative_to(PACKAGE.parent)}:{node.lineno} imports {name}"


def test_turbine_tech_assist_imports_nothing_from_the_main_bot():
    found = [hit for f in sorted(PACKAGE.rglob("*.py")) for hit in outside_imports(f)]

    assert found == []


def test_setup_rejects_unknown_settings():
    with pytest.raises(TypeError, match="not_a_setting"):
        setup(not_a_setting=1)
    for internal in ("content", "content_items", "notify_settings"):
        with pytest.raises(TypeError):
            setup(**{internal: 1})


def test_setup_applies_known_settings(monkeypatch):
    monkeypatch.setattr(SETTINGS, "timezone", "UTC")

    setup(timezone="Europe/Paris")

    assert SETTINGS.timezone == "Europe/Paris"


def home_callbacks(block):
    return [
        b.callback_data for row in block["reply_markup"].inline_keyboard for b in row
    ]


@pytest.mark.parametrize("buoy, shown", [(None, False), ("BUOY1", True)])
@pytest.mark.asyncio
async def test_weather_button_only_when_configured(monkeypatch, buoy, shown):
    monkeypatch.setattr(SETTINGS, "cefas_buoy", buoy)
    context = SimpleNamespace(
        bot_data={"is_turbine_tech_assist": True, "codes": {}, "parts": []},
        user_data={"is_admin": False},
    )

    block = await handle_block(context)

    assert ("turbine:weather" in home_callbacks(block)) is shown


def test_public_functions_are_documented_and_typed():
    import inspect

    import turbine_tech_assist

    for name in turbine_tech_assist.__all__:
        func = getattr(turbine_tech_assist, name)
        assert inspect.getdoc(func), name
        assert (
            inspect.signature(func).return_annotation is not inspect.Signature.empty
        ), name
