"""7 Universal Deterministic World State Machines — Zero Rigid Caps, Works for Cozy & Hardcore Alike.

1. 3D Social Impression (`impression`: fame / aura / trust).
2. Regional Attention / Spotlight (`attention`: rises with major acts, decays over days).
3. World Calendar (`world_calendar`: day-based countdown events that trigger or expire!).
4. NPC Social Graph (`npc_relations`: automatic attitude ripple propagation across allies/friends/rivals!).
5. Personal Haven / Base / Shop (`haven`: name, level, facilities[], comfort/defense).
6. Macro Ambient Index (`world_ambient`: name, intensity, trend, effect).
7. Regional Domain Control & Local Goods (`map_nodes` enriched with controller & local specialty/scarcity).
"""
from __future__ import annotations

from typing import Any


def ensure_universal_world_state(state: dict[str, Any], world_name: str = "") -> dict[str, Any]:
    """Safely initialize universal world state structures without overwriting existing data."""
    state.setdefault("impression", {"fame": 0, "aura": 0, "trust": 0})
    state.setdefault("attention", {"level": 0, "reason": "风平浪静"})
    state.setdefault("world_calendar", [])
    state.setdefault("npc_relations", [])
    state.setdefault("haven", {
        "name": "",
        "level": 1,
        "facilities": [],
        "note": "尚未建立专属据点/家园/小店",
    })
    state.setdefault("world_ambient", {
        "name": f"{world_name or '当地'}常规氛围",
        "intensity": 1,
        "trend": "平稳",
        "effect": "一切如常",
    })
    return state


def propagate_social_ripple(
    *,
    state: dict[str, Any],
    npcs: list[dict[str, Any]],
    target_npc_name: str,
    attitude_delta: int,
) -> list[str]:
    """When player shifts attitude with NPC A, propagate ripples along A's Social Graph (friends/allies/rivals)!"""
    if attitude_delta == 0:
        return []
    relations = state.get("npc_relations") or []
    deltas: list[str] = []
    positive_rels = {"盟友", "闺蜜", "死党", "师徒", "家人", "伴侣", "恋人", "好友", "同门", "同伴"}
    negative_rels = {"仇敌", "死对头", "情敌", "竞争对手", "宿敌"}

    for rel in relations:
        a = str(rel.get("a") or "")
        b = str(rel.get("b") or "")
        kind = str(rel.get("kind") or "")
        other = b if a == target_npc_name else (a if b == target_npc_name else "")
        if not other:
            continue
        npc_obj = next((n for n in npcs if n.get("name") == other), None)
        if not npc_obj or npc_obj.get("lock_level") == "full":
            continue
        ripple = 0
        if any(k in kind for k in positive_rels):
            ripple = 1 if attitude_delta > 0 else -1
        elif any(k in kind for k in negative_rels):
            ripple = -1 if attitude_delta > 0 else 1
        if ripple != 0:
            npc_obj["attitude"] = int(npc_obj.get("attitude") or 0) + ripple
            sign = "+" if ripple > 0 else ""
            deltas.append(f"🕸️ 关系传导：{other}({kind}) 态度 {sign}{ripple}")
    return deltas


def check_due_calendar_events(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Checks `world_calendar` against `world_time.day` and activates any events arriving today."""
    day = int((state.get("world_time") or {}).get("day") or 1)
    cal = state.get("world_calendar") or []
    due: list[dict[str, Any]] = []
    for ev in cal:
        if ev.get("status") == "upcoming" and int(ev.get("trigger_day") or 9999) <= day:
            ev["status"] = "active"
            due.append(ev)
    return due


def apply_universal_world_mutations(
    state: dict[str, Any],
    pulse: dict[str, Any],
    lexicon: dict[str, str],
) -> list[str]:
    """Apply universal world-engine fields from a World Pulse (impression, attention, calendar, relations, ambient)."""
    ensure_universal_world_state(state)
    deltas: list[str] = []
    if not isinstance(pulse, dict):
        return deltas

    # 1. 3D Social Impression deltas (no hard caps!)
    imp_d = pulse.get("impression_delta")
    if isinstance(imp_d, dict):
        imp = state["impression"]
        for key, lbl_key in (("fame", "fame_label"), ("aura", "aura_label"), ("trust", "trust_label")):
            try:
                dv = int(imp_d.get(key) or 0)
            except (TypeError, ValueError):
                dv = 0
            if dv != 0:
                imp[key] = int(imp.get(key) or 0) + dv
                sign = "+" if dv > 0 else ""
                deltas.append(f"🎭 {lexicon.get(lbl_key, key)} {sign}{dv}")

    # 2. Regional Attention / Spotlight delta (no hard upper cap, min 0)
    att_d = pulse.get("attention_delta")
    if isinstance(att_d, dict):
        try:
            dv = int(att_d.get("delta") or 0)
        except (TypeError, ValueError):
            dv = 0
        if dv != 0:
            att = state["attention"]
            att["level"] = max(0, int(att.get("level") or 0) + dv)
            if att_d.get("reason"):
                att["reason"] = str(att_d["reason"])[:40]
            sign = "+" if dv > 0 else ""
            deltas.append(f"🌟 {lexicon.get('attention_label', '关注度')} {sign}{dv} (当前{att['level']})")

    # 3. World Calendar event scheduling
    cal_new = pulse.get("calendar_add")
    if isinstance(cal_new, dict) and cal_new.get("title"):
        cal = state["world_calendar"]
        title = str(cal_new["title"]).strip()[:30]
        if not any(c.get("title") == title for c in cal):
            cur_day = int((state.get("world_time") or {}).get("day") or 1)
            t_day = max(cur_day + 1, int(cal_new.get("trigger_day") or (cur_day + 2)))
            cal.append({
                "id": f"cal_{len(cal) + 1}",
                "title": title,
                "trigger_day": t_day,
                "location": str(cal_new.get("location") or state.get("location") or "")[:24],
                "desc": str(cal_new.get("desc") or "")[:80],
                "status": "upcoming",
            })
            deltas.append(f"📅 新日程：第{t_day}天·{title}")

    # 4. NPC Social Graph relations
    for rel in (pulse.get("relations_add") or []):
        if isinstance(rel, dict) and rel.get("a") and rel.get("b") and rel.get("kind"):
            a, b, kind = str(rel["a"]).strip()[:24], str(rel["b"]).strip()[:24], str(rel["kind"]).strip()[:14]
            if a != b and not any({r.get("a"), r.get("b")} == {a, b} for r in state["npc_relations"]):
                state["npc_relations"].append({"a": a, "b": b, "kind": kind})
                deltas.append(f"🕸️ 关系浮现：{a} —{kind}→ {b}")

    # 5. Macro Ambient Index
    amb = pulse.get("ambient_update")
    if isinstance(amb, dict) and amb.get("name"):
        wa = state["world_ambient"]
        wa["name"] = str(amb["name"]).strip()[:24]
        if amb.get("intensity") is not None:
            try:
                wa["intensity"] = max(0, int(amb["intensity"]))
            except (TypeError, ValueError):
                pass
        if amb.get("trend"):
            wa["trend"] = str(amb["trend"])[:16]
        if amb.get("effect"):
            wa["effect"] = str(amb["effect"])[:70]

    return deltas
