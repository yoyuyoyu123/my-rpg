"""Dedicated World Engine Router — Universal Lexicon, World Calendar, Haven/Base & NPC Social Graph."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import dumps, get_conn, utcnow_iso
from app.engine.turn_loop import _load_session_bundle
from app.engine.world_sim import apply_world_pulse, tick_living_world
from app.world_engine.lexicon import generate_world_lexicon, resolve_world_lexicon
from app.world_engine.state_machines import ensure_universal_world_state

router = APIRouter(prefix="/api/v2/sessions/{session_id}/world", tags=["world"])


class CalendarReq(BaseModel):
    action: str = "add"  # add | complete
    id: str = ""
    title: str = ""
    trigger_day: int = 2
    location: str = ""
    desc: str = ""


class HavenReq(BaseModel):
    name: str | None = None
    note: str | None = None
    add_facility: str | None = None
    upgrade: bool = False


class RelationReq(BaseModel):
    a: str
    b: str
    kind: str


@router.get("/lexicon")
async def get_world_lexicon(session_id: str) -> dict[str, Any]:
    """Return this script's dynamically generated semantic skin (auto-generates & caches on first access)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    intent = bundle["intent"]
    state = ensure_universal_world_state(bundle["state"], bundle["world_name"])
    if not isinstance(intent.get("lexicon"), dict) or not intent["lexicon"].get("fame_label"):
        lex = await generate_world_lexicon(intent, state)
        intent["lexicon"] = lex
        with get_conn() as conn:
            conn.execute("UPDATE sessions SET intent_json = ?, updated_at = ? WHERE id = ?", (dumps(intent), utcnow_iso(), session_id))
    else:
        lex = resolve_world_lexicon(intent)
    return {"ok": True, "lexicon": lex, "state": state}


@router.post("/lexicon/regenerate")
async def regenerate_world_lexicon(session_id: str) -> dict[str, Any]:
    """Re-synthesize the semantic skin to match the current campaign's evolving tone & world."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    intent = bundle["intent"]
    state = ensure_universal_world_state(bundle["state"], bundle["world_name"])
    lex = await generate_world_lexicon(intent, state)
    intent["lexicon"] = lex
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET intent_json = ?, updated_at = ? WHERE id = ?", (dumps(intent), utcnow_iso(), session_id))
    return {"ok": True, "lexicon": lex}


@router.post("/calendar")
def mutate_calendar(session_id: str, req: CalendarReq) -> dict[str, Any]:
    """Schedule a future World Calendar event (Festival, Auction, Exam, Siege, Date...) or mark complete."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = ensure_universal_world_state(bundle["state"], bundle["world_name"])
    cal = state["world_calendar"]
    if req.action == "add" and req.title.strip():
        cur_day = int((state.get("world_time") or {}).get("day") or 1)
        cal.append({
            "id": f"cal_{uuid.uuid4().hex[:6]}",
            "title": req.title.strip()[:30],
            "trigger_day": max(cur_day, int(req.trigger_day or (cur_day + 1))),
            "location": req.location.strip()[:24] or state.get("location", ""),
            "desc": req.desc.strip()[:90],
            "status": "upcoming",
        })
    elif req.action == "complete" and req.id:
        for ev in cal:
            if ev.get("id") == req.id:
                ev["status"] = "done"
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?", (dumps(state), utcnow_iso(), session_id))
    return {"ok": True, "state": state}


@router.patch("/haven")
def update_haven(session_id: str, req: HavenReq) -> dict[str, Any]:
    """Build or upgrade Personal Haven / Base / Cafe / Farm / Safe House (universal across all genres)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = ensure_universal_world_state(bundle["state"], bundle["world_name"])
    haven = state["haven"]
    if req.name is not None and req.name.strip():
        haven["name"] = req.name.strip()[:28]
    if req.note is not None:
        haven["note"] = req.note.strip()[:100]
    if req.add_facility and req.add_facility.strip():
        fac = req.add_facility.strip()[:24]
        if fac not in haven.setdefault("facilities", []):
            haven["facilities"].append(fac)
    if req.upgrade:
        haven["level"] = int(haven.get("level") or 1) + 1
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?", (dumps(state), utcnow_iso(), session_id))
    return {"ok": True, "state": state}


@router.post("/relations")
def add_npc_relation(session_id: str, req: RelationReq) -> dict[str, Any]:
    """Add an edge to the NPC Social Graph (automatically propagates attitude ripples!)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = ensure_universal_world_state(bundle["state"], bundle["world_name"])
    a, b, kind = req.a.strip()[:24], req.b.strip()[:24], req.kind.strip()[:14]
    if not a or not b or a == b or not kind:
        raise HTTPException(400, "请输入两个不同的人物和关系类型")
    rels = state["npc_relations"]
    if not any({r.get("a"), r.get("b")} == {a, b} for r in rels):
        rels.append({"a": a, "b": b, "kind": kind})
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?", (dumps(state), utcnow_iso(), session_id))
    return {"ok": True, "state": state}


class WorldTickReq(BaseModel):
    provider: str | None = None


@router.post("/tick")
async def api_tick_world(session_id: str, req: WorldTickReq) -> dict[str, Any]:
    """Manually trigger one Living World Simulation pulse (advances offscreen factions, crises & player butterfly effects)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    pulse = await tick_living_world(
        intent=bundle["intent"],
        state=state,
        npcs=bundle["npcs"],
        turn_no=bundle["turn_no"],
        provider=req.provider,
    )
    locked_names = {n["name"] for n in bundle["npcs"] if n.get("lock_level") == "full"}
    w_deltas = apply_world_pulse(state, pulse, bundle["turn_no"], locked_npc_names=locked_names, intent=bundle["intent"])
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?", (dumps(state), utcnow_iso(), session_id))
    return {"ok": True, "pulse": pulse, "deltas": w_deltas, "state": state}
