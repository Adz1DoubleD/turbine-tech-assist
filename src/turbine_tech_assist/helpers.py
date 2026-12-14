"""Shared helpers: owner checks, error handling, searches and the content."""

import difflib
import re
from typing import Any
from urllib.parse import quote

from turbine_tech_assist.settings import SETTINGS, SKIPPED_WORDS
from turbine_tech_assist.store import DATA


def page_path(kind: str, item: dict[str, Any]) -> str:
    """The readable address of a fault code ("codes/14006"), library page
    ("library/gearbox/oil-change", its folders then its own title in words,
    which no other page in the same folder can share) or vessel
    ("vessels/3-windcat-38", found by the number, the words only for reading)."""
    if kind == "codes":
        return "codes/" + quote(str(item["code"]), safe="")
    words = re.sub(
        r"[^a-z0-9]+", "-", str(item.get("title") or item.get("name") or "").lower()
    ).strip("-")
    if kind == "library":
        parent = next(
            (n for n in DATA.content if n["id"] == item.get("parent_id")), None
        )
        return (page_path("library", parent) if parent else "library") + f"/{words}"
    return f"{kind}/{item['id']}" + (f"-{words}" if words else "")


def library_order(title: str) -> tuple[bool, list[Any]]:
    """Where a title sorts in the library: A to Z, numbers in number order, and
    anything called Other last."""
    return title.lower() == "other", [
        int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", title)
    ]


def is_test_mode() -> bool:
    return str(SETTINGS.test_mode).lower() in ("1", "true", "yes", "on")


def is_owner(user_id: Any) -> bool:
    owner = SETTINGS.owner_id
    if not owner:
        return False
    try:
        return int(user_id) == int(owner)
    except (TypeError, ValueError):
        return False


def find_wtg(text: str) -> tuple[str | None, dict[str, Any] | None]:
    """A turbine (A5, WTA05) or substation (OSS1, SS1, WTOSS1) by its full name, with its
    details if it's on the list."""
    prefix = SETTINGS.wtg_prefix.upper()
    typed = text.upper().replace(" ", "")
    match = re.fullmatch(rf"(?:{re.escape(prefix)})?([A-Z])(\d{{1,2}})", typed)
    substation = re.fullmatch(rf"(?:{re.escape(prefix)})?O?SS(\d{{1,2}})", typed)
    if match:
        info = f"{prefix}{match.group(1)}{int(match.group(2)):02d}"
    elif substation:
        info = f"{prefix}OSS{int(substation.group(1))}"
    else:
        return None, None
    return info, DATA.turbines.get(info)


def find_task_lists(text: str, limit: int = 10) -> list[int]:
    """Task list numbers closest to a number or name, best first, then in number
    order. Each word counts when it's in a word of the name or close to one, so
    typos still find it."""
    task_lists = DATA.task_lists
    q = text.strip().lower()
    if q.isdigit():
        return [int(q)] if int(q) in task_lists else []
    words = re.findall(r"\w+", q)
    scored = []
    for number, name in task_lists.items():
        name_words = re.findall(r"\w+", name.lower())
        score = 0.0
        for w in words:
            best = max(
                (
                    1.0 if w in n else difflib.SequenceMatcher(None, w, n).ratio()
                    for n in name_words
                ),
                default=0.0,
            )
            score += best if best >= 0.75 else 0.0
        if score:
            scored.append((-round(score, 2), number))
    return [number for _, number in sorted(scored)[:limit]]


def find_codes(
    query: str, codes: dict[str, dict[str, Any]], limit: int = 5
) -> list[dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return []

    scored: list[tuple[float, dict[str, Any]]] = []
    for c in codes.values():
        cl = str(c["code"]).lower()
        if cl == q:
            continue
        score: float
        if cl.startswith(q):
            score = 300 - (len(cl) - len(q))
        elif q in cl:
            score = 200 - abs(len(cl) - len(q))
        else:
            ratio = difflib.SequenceMatcher(None, q, cl).ratio()
            if ratio < 0.6:
                continue
            score = ratio * 100
        scored.append((score, c))

    scored.sort(key=lambda t: t[0], reverse=True)
    return [c for _, c in scored[:limit]]


def find_parts(
    query: str, parts: list[dict[str, Any]], limit: int = 8
) -> list[dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return []
    words = re.findall(r"\w+", q)

    scored: list[tuple[float, dict[str, Any]]] = []
    best: list[tuple[float, dict[str, Any]]] = []
    for p in parts:
        part_no = p["part_no"].lower()
        stock_no = (p.get("stock_no") or "").lower()
        desc = p["description"].lower()
        hay = f"{desc} {(p.get('location') or '').lower()}"
        if q in (part_no, stock_no):
            return [p]
        if part_no.startswith(q) or (stock_no and stock_no.startswith(q)):
            best.append((500, p))
            continue
        hits = sum(w in hay for w in words)
        if hits == len(words):
            score = 300 + sum(w in desc for w in words) * 40 - len(desc) / 10
            score -= 50 * sum(a in desc and a not in q for a in SKIPPED_WORDS)
            best.append((score, p))
            continue
        if hits:
            score = 100 * hits / len(words) + sum(w in desc for w in words) * 10
        else:
            ratio = difflib.SequenceMatcher(None, q, desc).ratio()
            if ratio < 0.6:
                continue
            score = ratio * 100
        scored.append((score, p))

    scored = best or scored
    scored.sort(key=lambda t: t[0], reverse=True)
    return [p for _, p in scored[:limit]]
