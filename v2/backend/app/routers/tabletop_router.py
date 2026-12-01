"""Tabletop & Character Mechanics Router (Rulesets, Dice Roll, LevelUp, Rest, Skills, Inventory, Profile, Debug)."""
from __future__ import annotations

import secrets
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import dumps, get_conn, utcnow_iso
from app.engine.phase2_systems import ensure_companion_card
from app.engine.rulesets import (
    get_ruleset,
    get_rulesets_payload,
    resolve_check_by_ruleset,
    resolve_coc_skill_growth,
    resolve_death_save,
    resolve_san_check,
)
from app.engine.turn_loop import _load_session_bundle

router = APIRouter(tags=["tabletop"])


class SkillActionReq(BaseModel):
    action: str  # add | toggle_active
    name: str
    category: str = "技能"
    description: str = ""


class InventoryActionReq(BaseModel):
    action: str  # add | toggle_equip
    name: str = ""
    item_id: str = ""
    category: str = "物品"
    quantity: int = 1
    description: str = ""



@router.post("/api/v2/sessions/{session_id}/skills")
def mutate_skills(session_id: str, req: SkillActionReq) -> dict[str, Any]:
    """0-token skill management: create custom skill or toggle active core."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    skills = state.setdefault("skills", [])
    if req.action == "add" and req.name.strip():
        skills.append({
            "name": req.name.strip()[:24],
            "category": req.category.strip()[:12] or "技能",
            "realm": "初窥门径",
            "proficiency": 0,
            "coefficient": 1.5,
            "active": False,
            "description": req.description.strip()[:80],
        })
    elif req.action == "toggle_active":
        for sk in skills:
            sk["active"] = (sk.get("name") == req.name) and not bool(sk.get("active"))
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "state": state}


@router.post("/api/v2/sessions/{session_id}/inventory")
def mutate_inventory(session_id: str, req: InventoryActionReq) -> dict[str, Any]:
    """0-token inventory management: add custom item or toggle equipped state."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    inv = state.setdefault("inventory", [])
    if req.action == "add" and req.name.strip():
        inv.append({
            "id": f"it_custom_{len(inv) + 1}",
            "name": req.name.strip()[:30],
            "category": req.category.strip()[:12] or "物品",
            "quantity": max(1, int(req.quantity or 1)),
            "equipped": False,
            "description": req.description.strip()[:80],
        })
    elif req.action == "toggle_equip":
        for it in inv:
            if it.get("id") == req.item_id or it.get("name") == req.name:
                it["equipped"] = not bool(it.get("equipped"))
                break
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "state": state}


class RollReq(BaseModel):
    kind: str = "check"  # check | dice | san | spend_luck | spend_inspiration | push_roll
    formula: str = "1d20"
    action: str = "自由检定"
    attr: str = ""
    skill: str = ""
    use_talent: bool = False
    dc: int = 60
    advantage: str = "normal"  # normal | advantage | disadvantage
    devils_bargain: bool = False
    loss_pass: int = 1
    loss_fail: int = 6


class RulesetSwitchReq(BaseModel):
    ruleset_id: str


@router.get("/api/v2/rulesets")
def list_rulesets() -> dict[str, Any]:
    """Return embedded TRPG/CRPG rulebooks, elemental combos, conditions, and Open5e CC-BY-4.0 SRD compendium."""
    return get_rulesets_payload()


@router.patch("/api/v2/sessions/{session_id}/ruleset")
def switch_session_ruleset(session_id: str, req: RulesetSwitchReq) -> dict[str, Any]:
    """Switch active TRPG/CRPG Ruleset Kernel and seed its meta-resources (激励/幸运/理智SAN/英雄点/AP)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    rs = get_ruleset(req.ruleset_id)
    intent = bundle["intent"]
    intent["ruleset_id"] = rs["id"]
    state = bundle["state"]
    res = state.setdefault("resources", {})
    caps = state.setdefault("resource_caps", {})
    for mr in (rs.get("meta_resources") or []):
        k = mr.get("key")
        if k and k not in res:
            res[k] = int(mr.get("init", 1))
            caps[k] = int(mr.get("max", 99))
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET intent_json = ?, state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(intent), dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "ruleset": rs, "intent": intent, "state": state}


class LevelUpReq(BaseModel):
    attr: str


class RestReq(BaseModel):
    kind: str = "short"  # short | long


class DebugMutateReq(BaseModel):
    action: str  # resource | xp | stat_points | clock_tick | clock_reset | status_add | status_del | encounter_end
    key: str = ""
    value: int = 0

    text: str = ""


@router.post("/api/v2/sessions/{session_id}/roll")
def manual_roll(session_id: str, req: RollReq) -> dict[str, Any]:
    """Authoritative TRPG manual dice roller, multi-system check, SAN check, Spend Luck, Inspiration & Push Roll (0 tokens)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    intent = bundle["intent"]
    clocks = bundle["clocks"]
    ruleset_id = str(intent.get("ruleset_id") or "wuji_hybrid")
    res = state.setdefault("resources", {})
    caps = state.setdefault("resource_caps", {})
    dirty = False
    clocks_dirty = False

    if req.kind == "dice":
        presets = {"1d20": (1, 20), "1d100": (1, 100), "2d6": (2, 6), "1d6": (1, 6), "1d10": (1, 10), "1d12": (1, 12)}
        cnt, sides = presets.get(req.formula, (1, 20))
        rolls = [secrets.randbelow(sides) + 1 for _ in range(cnt)]
        total = sum(rolls)
        result: dict[str, Any] = {
            "kind": "dice",
            "formula": req.formula,
            "rolls": rolls,
            "total": total,
            "action": req.action[:24] or f"掷骰 {req.formula}",
            "outcome": "大成功" if (sides == 20 and total == 20) or (sides == 100 and total >= 95) else ("大失败" if (sides == 20 and total == 1) or (sides == 100 and total <= 5) else f"点数 {total}"),
        }
    elif req.kind == "san":
        if "理智SAN" not in res:
            res["理智SAN"] = 65
            caps["理智SAN"] = 99
        san_res = resolve_san_check(int(res["理智SAN"]), req.loss_pass, req.loss_fail)
        res["理智SAN"] = san_res["san_after"]
        if san_res["bout_of_madness"] or san_res.get("indefinite_insanity"):
            tags = state.setdefault("status_tags", [])
            sym_tag = (san_res.get("symptom") or "疯狂发作")[:28]
            if sym_tag not in tags:
                tags.append(sym_tag)
        result = {"kind": "san", "action": req.action or "SAN 理智检定", "total": san_res["die"], **san_res}
        dirty = True
    elif req.kind == "death_save":
        ds_res = resolve_death_save(state.get("death_saves"))
        state["death_saves"] = ds_res["death_saves"]
        if ds_res["revived"]:
            hp_key = next((k for k in ("生命", "气血", "HP") if k in res), None)
            if hp_key:
                res[hp_key] = 1
        result = {"kind": "death_save", "action": "☠️ 死亡豁免 (1d20)", "total": ds_res["die"], **ds_res}
        dirty = True
    elif req.kind == "compel":
        # FATE Core Compel: volunteer a dramatic weakness/trouble to earn +1 Fate Point!
        res["命运点"] = min(9, int(res.get("命运点", 2)) + 1)
        caps.setdefault("命运点", 9)
        result = {
            "kind": "compel",
            "action": req.action or "🎭 FATE 主动强迫 (Compel)",
            "total": res["命运点"],
            "outcome": f"+1 命运点（当前 {res['命运点']}）",
        }
        dirty = True
    elif req.kind == "flashback":
        # Blades in the Dark Flashback: take +2 Stress to retroactively declare preparation!
        cur_s = int(res.get("压力", 0))
        new_s = min(9, cur_s + 2)
        res["压力"] = new_s
        caps.setdefault("压力", 9)
        trauma = new_s >= 9
        if trauma:
            tags = state.setdefault("status_tags", [])
            if "压力过载" not in tags:
                tags.append("压力过载")
        result = {
            "kind": "flashback",
            "action": req.action or "⏪ 暗夜刀锋 · 闪回布局",
            "total": new_s,
            "outcome": f"压力 +2 ({new_s}/9)" + (" · 触发过载！" if trauma else ""),
        }
        dirty = True
    elif req.kind == "spend_luck":
        last = state.get("last_check")
        if not isinstance(last, dict) or last.get("success") or last.get("outcome") == "大失败":
            raise HTTPException(400, "仅可对未大失败的失败检定烧幸运改命")
        need = int(last.get("luck_needed") or 0)
        if need <= 0:
            raise HTTPException(400, "当前检定无需烧幸运")
        cur_luck = int(res.get("幸运", 50))
        if cur_luck < need:
            raise HTTPException(400, f"幸运不足（需要 {need}，当前 {cur_luck}）")
        res["幸运"] = cur_luck - need
        caps.setdefault("幸运", 99)
        last["outcome"] = f"烧幸运(-{need})成功"
        last["success"] = True
        last["luck_spent"] = need
        last["luck_needed"] = 0
        state["last_check"] = last
        result = {"kind": "check", **last}
        dirty = True
    elif req.kind == "spend_inspiration":
        last = state.get("last_check")
        if not isinstance(last, dict):
            raise HTTPException(400, "没有可重掷的检定")
        meta_key = "英雄点" if "英雄点" in res else "激励"
        cur_pts = int(res.get(meta_key, 1))
        if cur_pts <= 0:
            raise HTTPException(400, f"{meta_key}不足")
        res[meta_key] = cur_pts - 1
        chk = resolve_check_by_ruleset(
            ruleset_id=ruleset_id,
            action=str(last.get("action") or "激励重掷"),
            attr_name=str(last.get("attr") or "体魄"),
            attr_value=int(last.get("attr_value") or 2),
            skill_name=str(last.get("skill") or ""),
            skill_bonus=int(last.get("skill_bonus") or 0),
            talent_name=str(last.get("talent") or ""),
            talent_bonus=int(last.get("talent_bonus") or 0),
            dc=int(last.get("dc") or 60),
            advantage=req.advantage,
        )
        chk["rerolled_by"] = meta_key
        state["last_check"] = chk
        result = {"kind": "check", **chk}
        dirty = True
    elif req.kind == "push_roll":
        last = state.get("last_check")
        if not isinstance(last, dict) or last.get("success") or last.get("pushed"):
            raise HTTPException(400, "仅可对首次失败的常规检定发动孤注一掷")
        chk = resolve_check_by_ruleset(
            ruleset_id=ruleset_id,
            action=str(last.get("action") or "孤注一掷"),
            attr_name=str(last.get("attr") or "体魄"),
            attr_value=int(last.get("attr_value") or 2),
            skill_name=str(last.get("skill") or ""),
            skill_bonus=int(last.get("skill_bonus") or 0),
            talent_name=str(last.get("talent") or ""),
            talent_bonus=int(last.get("talent_bonus") or 0),
            dc=int(last.get("dc") or 60),
            advantage=req.advantage,
        )
        chk["pushed"] = True
        if not chk["success"]:
            chk["outcome"] = "孤注一掷惨败"
        state["last_check"] = chk
        result = {"kind": "check", **chk}
        dirty = True
    else:
        attrs = state.get("attrs") or {}
        attr_name = req.attr if req.attr in attrs else next(iter(attrs.keys()), "体魄")
        attr_val = int(attrs.get(attr_name) or 2)
        skills = state.get("skills") or []
        sk = next((x for x in skills if x.get("name") == req.skill), None) if req.skill else None
        sk_bonus = round(float(sk.get("coefficient", 1.5)) * (1 + float(sk.get("proficiency", 0)) / 100)) if sk else 0
        talents = state.get("talents") or []
        tl_name = (talents[0].split("（")[0].split("(")[0].strip() if talents else "") if req.use_talent else ""
        tl_bonus = 10 if (req.use_talent and tl_name) else 0
        eff_adv = "advantage" if req.devils_bargain else req.advantage
        bargain_cost = ""
        if req.devils_bargain and clocks:
            c0 = clocks[0]
            c0["filled"] = min(int(c0.get("size") or 6), int(c0.get("filled") or 0) + 1)
            clocks_dirty = True
            bargain_cost = f"恶魔交易代价：进度钟「{c0['name']}」+1 ({c0['filled']}/{c0['size']})"
        chk = resolve_check_by_ruleset(
            ruleset_id=ruleset_id,
            action=req.action or f"{attr_name}检定",
            attr_name=attr_name,
            attr_value=attr_val,
            skill_name=sk["name"] if sk else "",
            skill_bonus=sk_bonus,
            talent_name=tl_name,
            talent_bonus=tl_bonus,
            dc=req.dc,
            advantage=eff_adv,
            hunger=int(res.get("失控值", 1)),
        )
        if bargain_cost:
            chk["bargain_cost"] = bargain_cost
        if chk.get("success") and sk:
            sk["improve_tick"] = True
            chk["skill_ticked"] = sk["name"]
        if int(chk.get("mark_xp") or 0) > 0:
            state.setdefault("level", 1)
            state["xp"] = int(state.get("xp") or 0) + int(chk["mark_xp"])
            while state["xp"] >= int(state["level"]) * 100:
                state["xp"] -= int(state["level"]) * 100
                state["level"] = int(state["level"]) + 1
                state["stat_points"] = int(state.get("stat_points") or 0) + 1
        result = {"kind": "check", **chk}
        state["last_check"] = chk
        dirty = True

    if dirty or clocks_dirty:
        with get_conn() as conn:
            conn.execute(
                "UPDATE sessions SET state_json = ?, clocks_json = ?, updated_at = ? WHERE id = ?",
                (dumps(state), dumps(clocks), utcnow_iso(), session_id),
            )
    return {"ok": True, "result": result, "state": state, "clocks": clocks}


@router.post("/api/v2/sessions/{session_id}/levelup")
def spend_stat_point(session_id: str, req: LevelUpReq) -> dict[str, Any]:
    """Spend 1 CRPG stat point to increase an attribute by +1 (0 tokens)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    pts = int(state.get("stat_points") or 0)
    attrs = state.get("attrs") or {}
    if pts <= 0:
        raise HTTPException(400, "当前没有可用的属性点")
    if req.attr not in attrs:
        raise HTTPException(400, f"属性 {req.attr} 不存在")
    attrs[req.attr] = int(attrs[req.attr]) + 1
    state["stat_points"] = pts - 1
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "state": state}


@router.post("/api/v2/sessions/{session_id}/rest")
def camp_rest(session_id: str, req: RestReq) -> dict[str, Any]:
    """CRPG Camp / Rest: short rest recovers 40%; long rest recovers 100%, clears exhaustion, and runs CoC 7e Skill Growth!"""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    res = state.setdefault("resources", {})
    caps = state.get("resource_caps") or {}
    recovered: list[str] = []
    improvements: list[dict[str, Any]] = []
    ratio = 1.0 if req.kind == "long" else 0.4
    for k, cap in caps.items():
        if k in res and k not in ("理智SAN", "幸运"):
            old = int(res[k])
            new_v = min(int(cap), old + max(1, round(int(cap) * ratio)))
            if new_v > old:
                res[k] = new_v
                recovered.append(f"{k} +{new_v - old}")
    if req.kind == "long":
        # D&D 5e Long Rest clears exhaustion / minor wounds
        before_tags = list(state.get("status_tags") or [])
        state["status_tags"] = [t for t in before_tags if not any(w in t for w in ("力竭", "疲惫", "轻伤", "疯狂"))]
        cleared = len(before_tags) - len(state["status_tags"])
        if cleared > 0:
            recovered.append(f"消除 {cleared} 项负面状态")
        # CoC 7e Skill Improvement Phase on all ticked skills!
        improvements = resolve_coc_skill_growth(state.get("skills") or [])
        for imp in improvements:
            if imp["improved"]:
                recovered.append(f"✦ {imp['name']} 领悟成长 +{imp['gain']}% (掷出{imp['roll']}>{imp['before']})")
            else:
                recovered.append(f"· {imp['name']} 未突破 (掷出{imp['roll']}≤{imp['before']})")
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "kind": req.kind, "recovered": recovered, "improvements": improvements, "state": state}



class ProfileUpdateReq(BaseModel):
    alignment: str | None = None
    high_concept: str | None = None
    flaw: str | None = None
    ideal: str | None = None
    bond: str | None = None
    backstory: str | None = None
    weather: str | None = None
    period: str | None = None
    toggle_party_npc: str | None = None  # npc name to add/remove from party



@router.patch("/api/v2/sessions/{session_id}/profile")
def update_profile_and_world(session_id: str, req: ProfileUpdateReq) -> dict[str, Any]:
    """0-token Character Sheet (Alignment/Aspects/Flaw/Bond/Backstory), Party roster & World Clock editor."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    prof = state.setdefault("profile", {
        "alignment": "中立善良",
        "high_concept": state.get("identity", ""),
        "flaw": "",
        "ideal": "",
        "bond": "",
        "backstory": "",
    })
    for field in ("alignment", "high_concept", "flaw", "ideal", "bond", "backstory"):
        val = getattr(req, field)
        if val is not None:
            prof[field] = str(val).strip()[:200]
    wt = state.setdefault("world_time", {"day": 1, "period": "黄昏", "weather": "阴云"})
    if req.weather is not None and req.weather.strip():
        wt["weather"] = req.weather.strip()[:16]
    if req.period is not None and req.period.strip():
        wt["period"] = req.period.strip()[:10]
    if req.toggle_party_npc:
        party = state.setdefault("party", [])
        companions = state.setdefault("companions", [])
        name = req.toggle_party_npc.strip()
        if name in party:
            party.remove(name)
            state["companions"] = [c for c in companions if c.get("name") != name]
        else:
            party.append(name)
            npc_obj = next((n for n in bundle["npcs"] if n.get("name") == name), {"name": name, "role": "同行者"})
            existing_c = next((c for c in companions if c.get("name") == name), None)
            card = ensure_companion_card(npc_obj, existing_c)
            if not existing_c:
                companions.append(card)
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "state": state}



@router.post("/api/v2/sessions/{session_id}/debug-mutate")
def debug_mutate(session_id: str, req: DebugMutateReq) -> dict[str, Any]:
    """2.0 Live GM Debugger: zero-token authoritative state/clock adjustment for testing & tuning."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    clocks = bundle["clocks"]
    if req.action == "resource" and req.key in (state.get("resources") or {}):
        caps = state.get("resource_caps") or {}
        nv = max(0, int(state["resources"][req.key]) + int(req.value))
        if req.key in caps:
            nv = min(int(caps[req.key]), nv)
        state["resources"][req.key] = nv
    elif req.action == "xp":
        state.setdefault("level", 1)
        state["xp"] = max(0, int(state.get("xp") or 0) + int(req.value))
        while state["xp"] >= int(state["level"]) * 100:
            state["xp"] -= int(state["level"]) * 100
            state["level"] = int(state["level"]) + 1
            state["stat_points"] = int(state.get("stat_points") or 0) + 1
    elif req.action == "stat_points":
        state["stat_points"] = max(0, int(state.get("stat_points") or 0) + int(req.value))
    elif req.action == "clock_tick":
        for c in clocks:
            if c.get("name") == req.key:
                c["filled"] = max(0, min(int(c.get("size") or 6), int(c.get("filled") or 0) + int(req.value or 1)))
    elif req.action == "clock_reset":
        for c in clocks:
            if c.get("name") == req.key:
                c["filled"] = 0
    elif req.action == "status_add" and req.text.strip():
        tags = state.setdefault("status_tags", [])
        if req.text.strip() not in tags:
            tags.append(req.text.strip()[:30])
    elif req.action == "status_del":
        state["status_tags"] = [t for t in (state.get("status_tags") or []) if t != req.text]
    elif req.action == "encounter_end":
        state["encounter"] = {"active": False, "name": "", "round": 0, "enemies": [], "environment": []}
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, clocks_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), dumps(clocks), utcnow_iso(), session_id),
        )
    return {"ok": True, "state": state, "clocks": clocks}
