"""CRPG Workshop Router (Dynamic Perks, Curio Shop & Bargain, N-Item Crafting, Clue Board & Deduction, Post-Combat Loot)."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import dumps, get_conn, utcnow_iso
from app.engine.phase2_systems import (
    craft_items_from_materials,
    detect_currency_key,
    generate_perk_choices,
    generate_shop_stock,
)
from app.engine.phase3_systems import deduce_from_clues
from app.engine.rulesets import resolve_check_by_ruleset
from app.engine.turn_loop import _load_session_bundle

router = APIRouter(tags=["workshop"])


class PerkGenReq(BaseModel):
    count: int = 3
    provider: str | None = None


class PerkPickReq(BaseModel):
    index: int


class ShopOpenReq(BaseModel):
    count: int = 4
    provider: str | None = None


class ShopBuyReq(BaseModel):
    item_id: str
    bargain: bool = False


class CraftReq(BaseModel):
    item_ids: list[str]
    goal: str = ""
    provider: str | None = None



@router.post("/api/v2/sessions/{session_id}/perks/generate")
async def api_generate_perks(session_id: str, req: PerkGenReq) -> dict[str, Any]:
    """Generate configurable N (2..6) bespoke level-up perks/金手指 (requires perk_points > 0)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    if "perk_points" not in state:
        state["perk_points"] = 1 if len(state.get("talents") or []) <= 1 else 0
    if int(state.get("perk_points") or 0) <= 0:
        raise HTTPException(400, "当前没有可用的专长点（升级即可获得 +1 专长点）")
    perks = await generate_perk_choices(
        intent=bundle["intent"], state=state, count=req.count, provider=req.provider
    )
    state["pending_perks"] = perks
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "perks": perks, "state": state}


@router.post("/api/v2/sessions/{session_id}/perks/pick")
def api_pick_perk(session_id: str, req: PerkPickReq) -> dict[str, Any]:
    """Claim one of the generated build perks, consuming 1 perk_point."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    if "perk_points" not in state:
        state["perk_points"] = 1 if len(state.get("talents") or []) <= 1 else 0
    if int(state.get("perk_points") or 0) <= 0:
        raise HTTPException(400, "当前没有可用的专长点（升级即可获得 +1 专长点）")
    perks = state.get("pending_perks") or []
    if req.index < 0 or req.index >= len(perks):
        raise HTTPException(400, "专长索引无效")
    chosen = perks[req.index]
    talents = state.setdefault("talents", [])
    label = f"{chosen['name']}（{chosen.get('effect', '')}）"
    if label not in talents:
        talents.append(label)
    attrs = state.get("attrs") or {}
    for k, dv in (chosen.get("attr_bonus") or {}).items():
        if k in attrs:
            try:
                attrs[k] = int(attrs[k]) + max(0, int(dv))
            except (TypeError, ValueError):
                pass
    state["perk_points"] = max(0, int(state.get("perk_points") or 1) - 1)
    state["pending_perks"] = []
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "chosen": chosen, "state": state}


@router.post("/api/v2/sessions/{session_id}/shop/open")
async def api_open_shop(session_id: str, req: ShopOpenReq) -> dict[str, Any]:
    """Generate a bespoke boutique curio shop of configurable N (2..8) items for the current location."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    shop = await generate_shop_stock(
        intent=bundle["intent"], state=state, count=req.count, provider=req.provider
    )
    state["active_shop"] = shop
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "shop": shop, "state": state}


@router.post("/api/v2/sessions/{session_id}/shop/buy")
def api_buy_shop_item(session_id: str, req: ShopBuyReq) -> dict[str, Any]:
    """Authoritative purchase with optional Charm/Social Bargain check (20% off on success)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    shop = state.get("active_shop") or {}
    items = shop.get("items") or []
    target = next((x for x in items if x.get("id") == req.item_id), None)
    if not target:
        raise HTTPException(404, "该商品已售罄或不存在")
    cur_key = shop.get("currency_key") or detect_currency_key(state)
    res = state.setdefault("resources", {})
    price = int(target.get("price") or 5)
    bargain_check = None
    if req.bargain:
        attrs = state.get("attrs") or {}
        cha_key = next((k for k in ("魅力", "社交", "口才", "智识") if k in attrs), next(iter(attrs.keys()), "魅力"))
        bargain_check = resolve_check_by_ruleset(
            ruleset_id=str(bundle["intent"].get("ruleset_id") or "wuji_hybrid"),
            action="商店议价",
            attr_name=cha_key,
            attr_value=int(attrs.get(cha_key) or 2),
            dc=58,
        )
        if bargain_check.get("success"):
            price = max(1, round(price * 0.8))
    cur_bal = int(res.get(cur_key, 0))
    if cur_bal < price:
        raise HTTPException(400, f"{cur_key}不足（需要 {price}，当前 {cur_bal}）")
    res[cur_key] = cur_bal - price
    inv = state.setdefault("inventory", [])
    inv.append({
        "id": f"it_shop_{uuid.uuid4().hex[:6]}",
        "name": target["name"],
        "category": target.get("category", "奇物"),
        "quantity": 1,
        "equipped": False,
        "check_bonus": int(target.get("check_bonus") or 0),
        "armor": int(target.get("armor") or 0),
        "trait": target.get("trait", ""),
        "description": target.get("description", ""),
    })
    shop["items"] = [x for x in items if x.get("id") != req.item_id]
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "paid": price, "currency_key": cur_key, "bargain_check": bargain_check, "bought": target, "state": state}


@router.post("/api/v2/sessions/{session_id}/craft")
async def api_craft_items(session_id: str, req: CraftReq) -> dict[str, Any]:
    """Authoritative N-item Crafting & Modification Workshop: consumes 2+ materials and forges a real-stat item."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    if len(req.item_ids) < 2:
        raise HTTPException(400, "请至少选择 2 件随身物品进行组合改装")
    state = bundle["state"]
    inv = state.setdefault("inventory", [])
    chosen_mats = [it for it in inv if it.get("id") in req.item_ids]
    if len(chosen_mats) < 2:
        raise HTTPException(400, "所选材料不足")
    forged = await craft_items_from_materials(
        intent=bundle["intent"], materials=chosen_mats, goal=req.goal, provider=req.provider
    )
    # Consume 1 qty of each selected material
    for m in chosen_mats:
        m["quantity"] = int(m.get("quantity") or 1) - 1
    state["inventory"] = [it for it in inv if int(it.get("quantity") or 0) > 0]
    new_item = {
        "id": f"it_craft_{uuid.uuid4().hex[:6]}",
        "name": forged["name"],
        "category": forged["category"],
        "quantity": 1,
        "equipped": True,
        "check_bonus": forged["check_bonus"],
        "armor": forged["armor"],
        "trait": forged["trait"],
        "description": forged["description"],
    }
    state["inventory"].append(new_item)
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "forged": new_item, "consumed": [m["name"] for m in chosen_mats], "state": state}



class ClueAddReq(BaseModel):
    title: str
    detail: str = ""


class ClueDeduceReq(BaseModel):
    clue_ids: list[str]
    hypothesis: str = ""
    provider: str | None = None



@router.post("/api/v2/sessions/{session_id}/clues/add")
def api_add_clue(session_id: str, req: ClueAddReq) -> dict[str, Any]:
    """Manually pin a clue onto the Clue Board (0 tokens)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    clues = state.setdefault("clues", [])
    clues.append({
        "id": f"cl_{uuid.uuid4().hex[:6]}",
        "title": req.title.strip()[:40],
        "detail": req.detail.strip()[:140],
        "turn_no": bundle["turn_no"],
    })
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?", (dumps(state), utcnow_iso(), session_id))
    return {"ok": True, "state": state}


@router.post("/api/v2/sessions/{session_id}/clues/deduce")
async def api_deduce_clues(session_id: str, req: ClueDeduceReq) -> dict[str, Any]:
    """Synthesize any 2+ clues with an authoritative Deduction check to crack mysteries & unlock secrets."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    clues = [c for c in (state.get("clues") or []) if c.get("id") in req.clue_ids]
    if len(clues) < 2:
        raise HTTPException(400, "请至少选择 2 条线索进行串联推理")
    attrs = state.get("attrs") or {}
    int_key = next((k for k in ("智识", "心智", "感知", "洞察") if k in attrs), next(iter(attrs.keys()), "心智"))
    chk = resolve_check_by_ruleset(
        ruleset_id=str(bundle["intent"].get("ruleset_id") or "wuji_hybrid"),
        action="线索串联推理",
        attr_name=int_key,
        attr_value=int(attrs.get(int_key) or 3),
        dc=55,
    )
    ded = await deduce_from_clues(
        intent=bundle["intent"],
        state=state,
        clues=clues,
        hypothesis=req.hypothesis,
        check_success=bool(chk.get("success")),
        provider=req.provider,
    )
    # Apply rewards: XP, Chronicle, optional unlocked location & quest!
    state.setdefault("level", 1)
    state["xp"] = int(state.get("xp") or 0) + int(ded.get("xp_reward") or 0)
    while state["xp"] >= int(state["level"]) * 100:
        state["xp"] -= int(state["level"]) * 100
        state["level"] = int(state["level"]) + 1
        state["stat_points"] = int(state.get("stat_points") or 0) + 1
    state.setdefault("chronicle", []).append(f"【推理破局】{ded['title']}：{ded['conclusion'][:50]}")
    if ded.get("unlock_location"):
        nodes = state.setdefault("map_nodes", [])
        if not any(n.get("name") == ded["unlock_location"] for n in nodes):
            cur = state.get("location") or ""
            nodes.append({
                "id": f"loc_ded_{uuid.uuid4().hex[:5]}",
                "name": ded["unlock_location"],
                "desc": f"通过推理「{ded['title']}」锁定的关键地点",
                "danger": "危险",
                "visited": False,
                "connected_to": [cur] if cur else [],
            })
    if ded.get("new_quest"):
        qs = state.setdefault("quests", [])
        if not any(q.get("title") == ded["new_quest"] for q in qs):
            qs.append({
                "id": f"q_ded_{uuid.uuid4().hex[:5]}",
                "title": ded["new_quest"],
                "kind": "主线",
                "status": "active",
                "next_step": ded["conclusion"][:60],
            })
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?", (dumps(state), utcnow_iso(), session_id))
    return {"ok": True, "check": chk, "deduction": ded, "state": state}


@router.post("/api/v2/sessions/{session_id}/loot/claim")
def api_claim_loot(session_id: str) -> dict[str, Any]:
    """1-click claim post-combat loot: currency + XP + items into inventory."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    loot = state.get("loot_pending")
    if not isinstance(loot, dict):
        raise HTTPException(400, "当前没有待拾取的战利品")
    res = state.setdefault("resources", {})
    ck = loot.get("currency_key") or detect_currency_key(state)
    res[ck] = int(res.get(ck) or 0) + int(loot.get("currency_amount") or 0)
    state.setdefault("level", 1)
    state["xp"] = int(state.get("xp") or 0) + int(loot.get("xp_gain") or 0)
    while state["xp"] >= int(state["level"]) * 100:
        state["xp"] -= int(state["level"]) * 100
        state["level"] = int(state["level"]) + 1
        state["stat_points"] = int(state.get("stat_points") or 0) + 1
    inv = state.setdefault("inventory", [])
    for it in (loot.get("items") or []):
        inv.append(it)
    state["loot_pending"] = None
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?", (dumps(state), utcnow_iso(), session_id))
    return {"ok": True, "claimed": loot, "state": state}


