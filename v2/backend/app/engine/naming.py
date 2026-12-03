"""Wuji 2.0 Anti-Cliché Naming (Verbalized Sampling, ported from 1.0 services/naming.py).

Defeats LLM mode collapse ("青石镇", "榆树村", "林风") by picking the lowest-probability
candidate within [0.05, 0.40], plus builds a zero-cost derived name table from active state.
"""
from __future__ import annotations

import re
from typing import Any

NAME_PROBABILITY_FLOOR = 0.05
NAME_PROBABILITY_CEILING = 0.40

CLICHE_NAMES = frozenset({
    "青石镇", "青石村", "榆树村", "黑岩城", "落日镇", "白石城", "风铃镇",
    "林风", "林凡", "叶凡", "苏婉儿", "苏清雪", "陈默", "陆沉", "萧炎",
})

SPOKEN_HINT_RE = re.compile(r'["“”「」『』]|开口|大声|说道|问道|喊道|告诉|搭话|回答')
INNER_THOUGHT_RE = re.compile(r'^(?:内心|心里|暗想|暗自|盘算|心想|默默想|（|[(])|心里想|暗自盘算|心想|心里嘀咕|默默思考')


def clean_candidates(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:24]
        if not name or name in seen:
            continue
        try:
            prob = float(item.get("probability", 0.25))
        except (TypeError, ValueError):
            prob = 0.25
        if prob > 1.0:
            prob = prob / 100.0
        prob = max(0.0, min(1.0, prob))
        seen.add(name)
        out.append({"name": name, "probability": prob})
    return out


def pick_name(candidates: list[dict[str, Any]]) -> str:
    """Verbalized Sampling: pick the lowest-probability non-cliché candidate in [0.05, 0.40]."""
    cleaned = clean_candidates(candidates)
    if not cleaned:
        return ""
    non_cliche = [c for c in cleaned if c["name"] not in CLICHE_NAMES]
    usable = non_cliche or cleaned
    in_band = [c for c in usable if NAME_PROBABILITY_FLOOR <= c["probability"] <= NAME_PROBABILITY_CEILING]
    if in_band:
        return min(in_band, key=lambda c: c["probability"])["name"]
    above_floor = [c for c in usable if c["probability"] >= NAME_PROBABILITY_FLOOR]
    if above_floor:
        return min(above_floor, key=lambda c: c["probability"])["name"]
    return usable[0]["name"]


def derived_name_table(state: dict[str, Any], npcs: list[dict[str, Any]]) -> str:
    """Builds a zero-cost canonical name table from active map nodes & NPCs to prevent renaming drift."""
    places: list[str] = []
    cur_loc = str(state.get("location") or "").strip()
    if cur_loc:
        places.append(cur_loc)
    for node in (state.get("map_nodes") or [])[:8]:
        n = str((node or {}).get("name") or "").strip()
        if n and n not in places:
            places.append(n)
    people = [str(n.get("name") or "").strip() for n in npcs[-10:] if n.get("name")]
    parts: list[str] = []
    if places:
        parts.append("地名:" + "、".join(places[:6]))
    if people:
        parts.append("人物:" + "、".join(people[:8]))
    return "｜".join(parts)


def classify_spoken(player_input: str) -> bool:
    """Deterministically classifies whether player input was spoken aloud vs unspoken inner thought."""
    text = str(player_input or "").strip()
    if not text:
        return True
    if INNER_THOUGHT_RE.search(text) and not SPOKEN_HINT_RE.search(text):
        return False
    return True
