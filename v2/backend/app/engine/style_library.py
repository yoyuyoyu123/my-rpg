"""Wuji 2.0 Style & Craft Exemplar Library — Few-shot prose anchoring for authentic novel feel.

Combines curated built-in exemplars (v2/backend/app/data/style_library.json) with
user-saved custom style chips persisted in V2_DATA_DIR/custom_styles.json.
"""
from __future__ import annotations

import json
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import V2_DATA_DIR

BUILTIN_STYLE_PATH = Path(__file__).resolve().parents[1] / "data" / "style_library.json"
CUSTOM_STYLE_PATH = V2_DATA_DIR / "custom_styles.json"


@lru_cache(maxsize=1)
def load_builtin_styles() -> list[dict[str, Any]]:
    if not BUILTIN_STYLE_PATH.exists():
        return []
    try:
        data = json.loads(BUILTIN_STYLE_PATH.read_text(encoding="utf-8"))
        return [dict(x, builtin=True) for x in data if isinstance(x, dict)]
    except Exception:
        return []


def load_custom_styles() -> list[dict[str, Any]]:
    if not CUSTOM_STYLE_PATH.exists():
        return []
    try:
        data = json.loads(CUSTOM_STYLE_PATH.read_text(encoding="utf-8"))
        return [dict(x, builtin=False) for x in data if isinstance(x, dict)]
    except Exception:
        return []


def save_custom_styles(items: list[dict[str, Any]]) -> None:
    clean = [
        {
            "id": str(x.get("id") or f"custom_{uuid.uuid4().hex[:8]}"),
            "name": str(x.get("name") or "自定义文风")[:40],
            "style": str(x.get("style") or "lightnovel")[:24],
            "scene": str(x.get("scene") or "any")[:24],
            "tags": [str(t).strip()[:16] for t in (x.get("tags") or []) if str(t).strip()][:8],
            "rhythm": [str(r).strip()[:80] for r in (x.get("rhythm") or []) if str(r).strip()][:4],
            "sample": str(x.get("sample") or "").strip()[:1000],
        }
        for x in items
        if isinstance(x, dict) and str(x.get("sample") or "").strip()
    ]
    CUSTOM_STYLE_PATH.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")


def list_all_styles() -> list[dict[str, Any]]:
    return load_custom_styles() + load_builtin_styles()


def add_custom_style(
    *,
    name: str,
    sample: str,
    style: str = "lightnovel",
    scene: str = "any",
    tags: list[str] | None = None,
    rhythm: list[str] | None = None,
) -> dict[str, Any]:
    items = load_custom_styles()
    entry = {
        "id": f"custom_{uuid.uuid4().hex[:8]}",
        "name": name.strip()[:40] or "我的自定义文风",
        "style": style.strip() or "lightnovel",
        "scene": scene.strip() or "any",
        "tags": [t.strip()[:16] for t in (tags or []) if t.strip()][:8],
        "rhythm": [r.strip()[:80] for r in (rhythm or []) if r.strip()][:4],
        "sample": sample.strip()[:1000],
    }
    items.insert(0, entry)
    save_custom_styles(items)
    return dict(entry, builtin=False)


def delete_custom_style(style_id: str) -> bool:
    items = load_custom_styles()
    kept = [x for x in items if x.get("id") != style_id]
    if len(kept) == len(items):
        return False
    save_custom_styles(kept)
    return True


def _infer_scene_bucket(
    *,
    turn_no: int,
    entry_mode: str,
    isekai_trope: str,
    event: dict[str, Any],
    selected_tags: list[str],
    world_name: str,
) -> str:
    mig_phase = event.get("migration_phase")
    if isinstance(mig_phase, int) and mig_phase < 4:
        if mig_phase in (0, 1, 2):
            return "prologue_origin"
        if mig_phase == 3:
            if isekai_trope == "underworld":
                return "transit_underworld"
            if isekai_trope == "goddess":
                return "prologue_goddess"
            if isekai_trope == "summon":
                return "prologue_summon"
            if isekai_trope == "world_voice":
                return "prologue_world_voice"
            return "prologue_trans"
    if turn_no == 0:
        if isekai_trope == "goddess":
            return "prologue_goddess"
        if isekai_trope == "summon":
            return "prologue_summon"
        if isekai_trope == "world_voice":
            return "prologue_world_voice"
        if isekai_trope == "underworld":
            return "transit_underworld"
        if entry_mode == "trans":
            return "prologue_trans"
        if entry_mode == "game":
            return "prologue_game"
    check = event.get("check") or {}
    if check.get("outcome") in ("大成功", "完全成功 (10+)", "华丽成功 (+免费优势)", "爆骰大成功!"):
        return "payoff"
    beat = str(event.get("emotional_beat") or "")
    summary = str(event.get("event_summary") or "")
    if any(k in beat or k in summary for k in ("爆发", "战斗", "交手", "突袭", "击退", "对决")):
        return "combat"
    tag_blob = " ".join(selected_tags) + " " + world_name
    if any(k in tag_blob for k in ("搞笑", "沙雕", "喜剧", "欢乐", "吐槽")):
        return "comedy"
    if any(k in tag_blob for k in ("温馨", "日常", "种田", "治愈", "美食", "经营", "慢生活")):
        return "cozy"
    return "daily"


def pick_style_exemplar(
    *,
    style: str,
    intent: dict[str, Any],
    event: dict[str, Any],
    turn_no: int,
) -> dict[str, Any] | None:
    """Selects the single best Few-shot style exemplar with 0ms latency."""
    # 1. Explicit per-session custom style chip or pinned style_id takes top priority
    custom_sample = str(intent.get("custom_style_sample") or "").strip()
    if custom_sample:
        return {
            "id": "session_custom",
            "name": str(intent.get("custom_style_name") or "本局自定义文风"),
            "style": style,
            "rhythm": ["严格贴合下方玩家指定的样文语感、句长与对白节奏"],
            "sample": custom_sample[:1000],
        }

    all_items = list_all_styles()
    pinned_id = str(intent.get("style_exemplar_id") or "").strip()
    if pinned_id:
        hit = next((x for x in all_items if x.get("id") == pinned_id), None)
        if hit:
            return hit

    if not all_items:
        return None

    entry_mode = str(intent.get("entry_mode") or "native")
    isekai_trope = str(intent.get("isekai_trope") or "")
    selected_tags = [str(t) for t in (intent.get("selected_tags") or [])]
    world_name = str(intent.get("world_name") or "")
    scene_bucket = _infer_scene_bucket(
        turn_no=turn_no,
        entry_mode=entry_mode,
        isekai_trope=isekai_trope,
        event=event,
        selected_tags=selected_tags,
        world_name=world_name,
    )

    best: dict[str, Any] | None = None
    best_score = -1
    for item in all_items:
        score = 0
        if item.get("style") == style:
            score += 10
        if item.get("scene") == scene_bucket:
            score += 12
        elif item.get("scene") == "daily" and scene_bucket in ("daily", "comedy", "cozy"):
            score += 3
        elif item.get("scene") == "any":
            score += 4
        # Tag overlap boost
        item_tags = set(str(t) for t in (item.get("tags") or []))
        overlap = sum(1 for t in selected_tags if t in item_tags)
        score += overlap * 3
        # On Turn 0 trans/game/trope, strongly prefer prologue exemplar even if user picked webnovel
        if turn_no == 0 and scene_bucket.startswith("prologue_") and item.get("scene") == scene_bucket:
            score += 18
        if score > best_score:
            best_score = score
            best = item
    return best
