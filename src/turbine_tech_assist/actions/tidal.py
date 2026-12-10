"""Which turbines are tidal, and how high the bank is at each."""

from ..db import setting_save, wtg_bank_set
from ..helpers import find_wtg
from ..settings import SETTINGS
from ..store import DATA

BANKS = (-20.0, 20.0)
DATUMS = (0.0, 10.0)
MSL_ESTIMATE = 2.7
SURGE_SHOWN = 0.2


async def set_bank_height(wtg_typed: str, typed: str) -> tuple[bool, str]:
    """Make a turbine tidal with its bank height, change it, or with a blank height
    make it not tidal. Returns whether it was saved and why not."""
    wtg, info = find_wtg(wtg_typed)
    if not info or str(wtg)[len(SETTINGS.wtg_prefix) :].upper().startswith("OSS"):
        return False, f"⚠️ {wtg_typed.strip() or 'That'} isn't a turbine on the list."
    try:
        bank = (
            round(float(typed.replace(",", ".").removesuffix("m").strip()), 2)
            if typed.strip()
            else None
        )
    except ValueError:
        return False, "⚠️ The bank height must be a number of metres, like 1.2."
    if bank is not None and not BANKS[0] <= bank <= BANKS[1]:
        return False, f"⚠️ The bank height must be {BANKS[0]:g} to {BANKS[1]:g} m."
    if bank == info.get("bank_height"):
        return False, "ℹ️ Nothing changed."
    await wtg_bank_set(str(wtg), bank)
    info["bank_height"] = bank
    return True, (
        f"✅ {wtg} is tidal: the bank is {bank:g} m above Chart Datum."
        if bank is not None
        else f"✅ {wtg} is no longer tidal."
    )


async def set_datum(typed: str) -> tuple[bool, str]:
    """Change how far mean sea level is above Chart Datum at the farm, used to
    turn WindQuest's water levels into heights over the bank. Returns whether it
    was saved and why not."""
    try:
        metres = round(float(typed.replace(",", ".").removesuffix("m").strip()), 2)
    except ValueError:
        return False, "⚠️ Mean sea level must be a number of metres, like 2.7."
    if not DATUMS[0] <= metres <= DATUMS[1]:
        return False, f"⚠️ Mean sea level must be {DATUMS[0]:g} to {DATUMS[1]:g} m."
    if metres == DATA.msl_above_cd:
        return False, "ℹ️ Nothing changed."
    await setting_save("msl_above_cd", str(metres))
    DATA.msl_above_cd = metres
    return True, f"✅ Mean sea level is now {metres:g} m above Chart Datum."
