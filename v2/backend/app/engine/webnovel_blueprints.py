"""Wuji 2.0 Webnovel Structural Blueprint Library & 4-Stage Loop Engine.

Replaces aimless LLM improvisation with 8 proven Chinese & Japanese webnovel
narrative blueprints (*凡人修仙传*, *诡秘之主*, *超神机械师*, *莽荒纪*, *大奉打更人*,
*Overlord 骨王*, *转生史莱姆*, *退队流/盾勇*), each running the classic 4-stage loop:
  buildup (发育蓄势) -> obstacle (遇阻承压) -> payoff (破局爽点) -> upgrade (收获升阶/换图)
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

BLUEPRINTS_PATH = Path(__file__).resolve().parents[1] / "data" / "webnovel_blueprints.json"

STAGE_ORDER = ("buildup", "obstacle", "payoff", "upgrade")

OBSTACLE_HINTS = ("冲突", "挑衅", "围攻", "危机", "查案", "调查", "潜入", "对质", "试炼", "比武", "袭击")
PAYOFF_HINTS = ("反击", "底牌", "大招", "打脸", "破案", "突破", "斩", "碾压", "揭穿", "秒杀", "爆兵", "摊牌")


@lru_cache(maxsize=1)
def load_blueprints() -> list[dict[str, Any]]:
    if not BLUEPRINTS_PATH.exists():
        return []
    try:
        data = json.loads(BLUEPRINTS_PATH.read_text(encoding="utf-8"))
        return [x for x in data if isinstance(x, dict) and x.get("id")]
    except Exception:
        return []


def list_blueprints_summary() -> list[dict[str, Any]]:
    """Lightweight list for frontend Session Zero picker."""
    return [
        {
            "id": bp["id"],
            "name": bp["name"],
            "icon": bp.get("icon", "📖"),
            "references": bp.get("references") or [],
            "summary": bp.get("summary", ""),
        }
        for bp in load_blueprints()
    ]


def get_blueprint(blueprint_id: str) -> dict[str, Any] | None:
    bid = str(blueprint_id or "").strip()
    if not bid:
        return None
    return next((bp for bp in load_blueprints() if bp.get("id") == bid), None)


def match_blueprint(intent: dict[str, Any], state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Deterministically selects the best-fit webnovel blueprint for this campaign."""
    all_bps = load_blueprints()
    if not all_bps:
        return {}

    explicit_id = str(intent.get("blueprint_id") or "").strip()
    if explicit_id:
        hit = get_blueprint(explicit_id)
        if hit:
            return hit

    trope = str(intent.get("isekai_trope") or "").strip()
    if trope == "summon":
        return get_blueprint("expelled_revenge") or all_bps[0]
    if trope == "underworld":
        return get_blueprint("talent_breakthrough") or all_bps[0]
    if trope == "game_shutdown" or str(intent.get("entry_mode") or "") == "game":
        return get_blueprint("mechanic_fourth_calamity") or all_bps[0]

    world_id = str(intent.get("world_id") or "").lower()
    ns = intent.get("narrative_structure") or {}
    blob = " ".join([
        world_id,
        str(intent.get("world_name") or ""),
        str(intent.get("tone") or ""),
        str(intent.get("custom_brief") or ""),
        " ".join(str(t) for t in (intent.get("selected_tags") or [])),
        " ".join(str(v) for v in ns.values()),
        " ".join(str(t) for t in ((state or {}).get("talents") or [])),
    ]).lower()

    best = all_bps[0]
    best_score = -1
    for bp in all_bps:
        score = 0
        if world_id in (bp.get("match_worlds") or []):
            score += 4
        for kw in bp.get("match_tags") or []:
            if kw.lower() in blob:
                score += 5
        for ref in bp.get("references") or []:
            if ref.lower() in blob:
                score += 10
        if score > best_score:
            best_score = score
            best = bp
    return best


def init_arc_loop(intent: dict[str, Any], state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Initializes state['story_fsm']['arc_loop'] bound to a proven webnovel blueprint."""
    bp = match_blueprint(intent, state)
    bp_id = str(bp.get("id") or "talent_breakthrough")
    st0 = (bp.get("stages") or {}).get("buildup") or {}
    return {
        "blueprint_id": bp_id,
        "blueprint_name": str(bp.get("name") or "标准网文循环"),
        "cycle": 1,
        "stage": "buildup",
        "stage_label": str(st0.get("label") or "发育蓄势"),
        "turns_in_stage": 0,
    }


def step_arc_loop(
    *,
    arc: dict[str, Any],
    intent: dict[str, Any],
    state: dict[str, Any],
    player_input: str,
    turn_no: int,
    potential: float,
    has_encounter: bool,
    forced_reward: bool,
    pacing_speed: str = "free",
) -> dict[str, Any]:
    """Deterministically advances the 4-stage webnovel loop (buildup -> obstacle -> payoff -> upgrade).

    Adapts stage dwell length to pacing_speed ('free' = relaxed 3-4 turns buildup, 'fast' = snappy 2 turns),
    and immediately responds to encounters, payoff potential, and explicit player intent.
    """
    bp = get_blueprint(str(arc.get("blueprint_id") or "")) or match_blueprint(intent, state)
    if not bp:
        return {"stage": "buildup", "stage_label": "发育蓄势", "adjudicator_note": "", "writer_note": ""}

    arc["blueprint_id"] = bp["id"]
    arc["blueprint_name"] = bp["name"]
    stage = str(arc.get("stage") or "buildup")
    turns_in = int(arc.get("turns_in_stage") or 0)
    text = str(player_input or "").strip()
    buildup_cap = 4 if pacing_speed == "free" else 2

    if turn_no > 0:
        turns_in += 1
        if stage == "buildup":
            if has_encounter or any(k in text for k in OBSTACLE_HINTS) or (turns_in >= buildup_cap and potential >= 0.45):
                stage = "obstacle"
                turns_in = 0
        elif stage == "obstacle":
            if forced_reward or potential >= 0.65 or any(k in text for k in PAYOFF_HINTS) or turns_in >= 2:
                stage = "payoff"
                turns_in = 0
        elif stage == "payoff":
            if turns_in >= 1:
                stage = "upgrade"
                turns_in = 0
        elif stage == "upgrade":
            if turns_in >= 1:
                stage = "buildup"
                turns_in = 0
                arc["cycle"] = int(arc.get("cycle") or 1) + 1

    arc["stage"] = stage
    arc["turns_in_stage"] = turns_in
    stage_cfg = (bp.get("stages") or {}).get(stage) or {}
    stage_label = str(stage_cfg.get("label") or stage)
    arc["stage_label"] = stage_label

    cycle = int(arc.get("cycle") or 1)
    header = f"📖 网文蓝图《{bp['name']}》第{cycle}轮 · {stage_label}"
    adj_note = f"【{header}】{stage_cfg.get('adjudicator', '')}" if stage_cfg.get("adjudicator") else ""
    writer_note = f"【{header}】{stage_cfg.get('writer', '')}" if stage_cfg.get("writer") else ""

    return {
        "blueprint_id": bp["id"],
        "blueprint_name": bp["name"],
        "cycle": cycle,
        "stage": stage,
        "stage_label": stage_label,
        "adjudicator_note": adj_note,
        "writer_note": writer_note,
    }
