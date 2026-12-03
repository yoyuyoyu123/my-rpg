"""Wuji 2.0 Research & World Loader — uses ALL 551 works (including all 187 manga) + 10 built-in worlds."""
from __future__ import annotations

import importlib.util
import json
import random
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import REPO_ROOT

CATALOG_PATH = REPO_ROOT / "data" / "worlds" / "catalog.json"
RESEARCH_DB_PATH = REPO_ROOT / "research" / "research_db.json"
WORLD_CONTENT_PATH = REPO_ROOT / "backend" / "app" / "domain" / "world_content.py"


def _load_v1_world_content() -> dict[str, Any]:
    if not WORLD_CONTENT_PATH.exists():
        return {}
    spec = importlib.util.spec_from_file_location("v1_world_content", str(WORLD_CONTENT_PATH))
    if not spec or not spec.loader:
        return {}
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, "WORLD_CONTENT", {}) or {}

WORLD_FRAME_KEYWORDS: dict[str, tuple[str, ...]] = {
    "wuxia": ("武侠", "江湖", "古风", "侠客", "朝堂", "门派"),
    "xianxia": ("仙侠", "修仙", "玄幻", "修真", "长生", "宗门"),
    "fantasy": ("奇幻", "异世界", "剑与魔法", "冒险", "魔法", "迷宫", "勇者"),
    "history": ("历史", "古代", "科举", "种田", "民国", "市井", "朝堂"),
    "modernlife": ("都市", "职场", "生活", "日常", "美食", "演艺", "校园"),
    "occult": ("异闻", "灵异", "都市怪谈", "超能力", "推理", "悬疑"),
    "cyber": ("赛博", "科幻", "近未来", "人工智能", "机甲", "废土"),
    "space": ("星际", "科幻", "太空", "宇宙", "殖民", "文明"),
    "apocalypse": ("末日", "废土", "生存", "灾变", "丧尸", "规则"),
    "horror": ("恐怖", "诡秘", "克苏鲁", "怪谈", "悬疑", "规则副本"),
}

REALISTIC_WORLDS = {"history", "modernlife"}
FANTASY_NOISE_TAGS = ("长生", "境界升级", "修仙", "魔法", "人外", "AI", "宇宙", "异世界", "系统", "穿越", "克苏鲁")


def _strip_legacy_status_bar(prompt: str) -> str:
    text = str(prompt or "")
    text = re.sub(r"【状态栏】[\s\S]*?(?=【|$)", "", text)
    text = re.sub(r"【任务】[\s\S]*?(?=【|$)", "", text)
    return text.strip()


@lru_cache(maxsize=1)
def load_worlds() -> list[dict[str, Any]]:
    raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    items = raw.get("worlds") if isinstance(raw, dict) else raw
    WORLD_CONTENT = _load_v1_world_content()

    out: list[dict[str, Any]] = []
    for w in items or []:
        wid = w["id"]
        wc = WORLD_CONTENT.get(wid) or {}
        out.append({
            "id": wid,
            "name": w["name"],
            "family": w.get("family", ""),
            "color": w.get("color", "#c8a96e"),
            "skill_label": w.get("skillLabel", "技能"),
            "card": w.get("card") or {},
            "presets": w.get("presets") or [],
            "daily": w.get("daily") or [],
            "prompt": _strip_legacy_status_bar(wc.get("prompt", "")),
            "flavor": wc.get("flavor", ""),
            "naming": wc.get("naming", ""),
        })
    return out


def get_world(world_id: str) -> dict[str, Any] | None:
    for w in load_worlds():
        if w["id"] == world_id:
            return w
    return None


@lru_cache(maxsize=1)
def load_research_works() -> list[dict[str, Any]]:
    """Loads ALL 551 deduplicated works (China webnovels + Japan LNs + all 187 manga)."""
    if not RESEARCH_DB_PATH.exists():
        return []
    data = json.loads(RESEARCH_DB_PATH.read_text(encoding="utf-8"))
    works = data.get("works") if isinstance(data, dict) else []
    return [w for w in works if isinstance(w, dict)]


def sample_research_inspirations(
    world_id: str,
    count: int = 3,
    *,
    custom_keywords: str = "",
    seed: int | None = None,
) -> list[dict[str, Any]]:
    """Samples concrete narrative structures & protagonist roles from the 551-work DB."""
    works = load_research_works()
    if not works:
        return []

    kws = list(WORLD_FRAME_KEYWORDS.get(world_id, ()))
    if custom_keywords:
        kws.extend(re.findall(r"[\u4e00-\u9fff]{2,6}", custom_keywords)[:8])

    scored: list[tuple[int, dict[str, Any]]] = []
    for w in works:
        tags = w.get("canonical_tags") or []
        raw_tags = w.get("raw_tags") or []
        haystack = " ".join(tags + raw_tags + [str(w.get("protagonist_role") or ""), str(w.get("narrative_features") or "")])
        if world_id in REALISTIC_WORLDS and any(noise in haystack for noise in FANTASY_NOISE_TAGS):
            continue
        score = sum(2 for kw in kws if kw in haystack)
        if w.get("protagonist_role") and w.get("narrative_features"):
            score += 1
        if score > 0 or not kws:
            scored.append((score, w))

    scored.sort(key=lambda x: x[0], reverse=True)
    pool = [w for _, w in scored[:40]] or works[:40]
    rng = random.Random(seed)
    chosen = rng.sample(pool, k=min(count, len(pool)))
    return [
        {
            "medium": w.get("medium", ""),
            "protagonist_role": str(w.get("protagonist_role") or "")[:120],
            "narrative_features": str(w.get("narrative_features") or "")[:160],
            "why_included": str(w.get("why_included") or "")[:140],
            "tags": (w.get("canonical_tags") or [])[:6],
        }
        for w in chosen
    ]
