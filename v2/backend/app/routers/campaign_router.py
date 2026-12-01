"""Campaign Lifecycle Router (Memory, Turn Edit, Rollback, NPC Lock, Fork S/L, Novel & Module Export/Import, Chapters, Travel, Ending, Mechanics)."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.db import dumps, get_conn, loads, utcnow_iso
from app.engine.crpg_systems import format_novel_markdown
from app.engine.phase2_systems import summarize_chapter
from app.engine.phase3_systems import build_campaign_module, evaluate_campaign_ending, roll_travel_event
from app.engine.style_library import add_custom_style, delete_custom_style, list_all_styles
from app.engine.turn_loop import _load_session_bundle

router = APIRouter(tags=["campaign"])


class MemoryActionReq(BaseModel):
    kind: str  # pin_add | pin_del | lore_add | lore_del
    id: str = ""
    name: str = ""
    keywords: list[str] = Field(default_factory=list)
    text: str = ""


class EditTurnReq(BaseModel):
    narrative: str = Field(..., min_length=1, max_length=12000)


class UpdateNpcReq(BaseModel):
    lock_level: str | None = None  # none | profile | full
    speaking_style: str | None = None
    role: str | None = None



@router.post("/api/v2/sessions/{session_id}/memory")
def mutate_memory(session_id: str, req: MemoryActionReq) -> dict[str, Any]:
    """2.0-native Pins (locked facts) & keyword-triggered Lorebook entries."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    intent = bundle["intent"]
    pins = intent.setdefault("pins", [])
    lorebook = intent.setdefault("lorebook", [])
    if req.kind == "pin_add" and req.text.strip():
        pins.append({"id": f"pin_{uuid.uuid4().hex[:8]}", "text": req.text.strip()[:240]})
    elif req.kind == "pin_del":
        intent["pins"] = [x for x in pins if x.get("id") != req.id]
    elif req.kind == "lore_add" and req.name.strip() and req.text.strip():
        kws = [k.strip() for k in req.keywords if k.strip()] or [req.name.strip()]
        lorebook.append({
            "id": f"lore_{uuid.uuid4().hex[:8]}",
            "name": req.name.strip()[:40],
            "keywords": kws[:8],
            "text": req.text.strip()[:400],
        })
    elif req.kind == "lore_del":
        intent["lorebook"] = [x for x in lorebook if x.get("id") != req.id]
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET intent_json = ?, updated_at = ? WHERE id = ?",
            (dumps(intent), utcnow_iso(), session_id),
        )
    return {"ok": True, "intent": intent}


@router.patch("/api/v2/sessions/{session_id}/turns/{turn_no}")
def edit_turn(session_id: str, turn_no: int, req: EditTurnReq) -> dict[str, Any]:
    """📝 修订这段 — 0 tokens, edits persisted narrative directly."""
    with get_conn() as conn:
        res = conn.execute(
            "UPDATE turns SET narrative = ? WHERE session_id = ? AND turn_no = ?",
            (req.narrative, session_id, turn_no),
        )
        if res.rowcount == 0:
            raise HTTPException(404, "回合不存在")
    return {"ok": True, "turn_no": turn_no, "narrative": req.narrative}


@router.post("/api/v2/sessions/{session_id}/rollback")
def rollback_last_turn(session_id: str) -> dict[str, Any]:
    """Atomic undo of the latest turn, restoring pre-turn state, clocks, and NPCs."""
    with get_conn() as conn:
        last = conn.execute(
            "SELECT * FROM turns WHERE session_id = ? ORDER BY turn_no DESC LIMIT 1", (session_id,)
        ).fetchone()
        if not last or last["turn_no"] == 0:
            raise HTTPException(400, "开局回合不可撤销")
        snap = loads(last["state_snapshot_json"], {})
        conn.execute("DELETE FROM turns WHERE id = ?", (last["id"],))
        new_turn_no = max(0, int(last["turn_no"]) - 1)
        conn.execute(
            "UPDATE sessions SET turn_no = ?, state_json = ?, clocks_json = ?, updated_at = ? WHERE id = ?",
            (new_turn_no, dumps(snap.get("state") or {}), dumps(snap.get("clocks") or []), utcnow_iso(), session_id),
        )
        conn.execute("DELETE FROM npcs WHERE session_id = ?", (session_id,))
        for n in (snap.get("npcs") or []):
            conn.execute(
                """
                INSERT INTO npcs (id, session_id, name, role, speaking_style, micro_status, attitude, lock_level, knows_json, memoir, updated_turn)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    n["id"], session_id, n["name"], n.get("role", ""), n.get("speaking_style", ""),
                    n.get("micro_status", ""), int(n.get("attitude", 0)), n.get("lock_level", "none"),
                    dumps(n.get("knows") or []), n.get("memoir", ""), int(n.get("updated_turn", new_turn_no)),
                ),
            )
    return _load_session_bundle(session_id) or {}


@router.patch("/api/v2/sessions/{session_id}/npcs/{npc_id}")
def update_npc(session_id: str, npc_id: str, req: UpdateNpcReq) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM npcs WHERE session_id = ? AND id = ?", (session_id, npc_id)).fetchone()
        if not row:
            raise HTTPException(404, "NPC 不存在")
        lock = req.lock_level if req.lock_level in ("none", "profile", "full") else row["lock_level"]
        sp = req.speaking_style if req.speaking_style is not None else row["speaking_style"]
        role = req.role if req.role is not None else row["role"]
        conn.execute(
            "UPDATE npcs SET lock_level = ?, speaking_style = ?, role = ? WHERE session_id = ? AND id = ?",
            (lock, sp[:40], role[:30], session_id, npc_id),
        )
    return {"ok": True, "id": npc_id, "lock_level": lock, "speaking_style": sp, "role": role}



class ForkSessionReq(BaseModel):
    label: str = ""


@router.post("/api/v2/sessions/{session_id}/fork")
def fork_session(session_id: str, req: ForkSessionReq) -> dict[str, Any]:
    """CRPG S/L Branch Save: atomically clones the entire session (state, clocks, turns, NPCs) into a parallel save slot."""
    with get_conn() as conn:
        src = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not src:
            raise HTTPException(404, "源存档不存在")
        new_id = uuid.uuid4().hex[:16]
        now = utcnow_iso()
        suffix = req.label.strip()[:20] or f"分支@T{int(src['turn_no']) + 1}"
        new_title = f"{src['title']} · {suffix}"[:64]
        conn.execute(
            """
            INSERT INTO sessions (id, title, world_id, world_name, pace, narrative_style, turn_no, intent_json, state_json, clocks_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id, new_title, src["world_id"], src["world_name"], src["pace"],
                src["narrative_style"], src["turn_no"], src["intent_json"],
                src["state_json"], src["clocks_json"], now, now,
            ),
        )
        for t in conn.execute("SELECT * FROM turns WHERE session_id = ? ORDER BY turn_no ASC", (session_id,)).fetchall():
            conn.execute(
                """
                INSERT INTO turns (session_id, turn_no, mode, player_input, event_json, narrative, options_json, deltas_json, state_snapshot_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id, t["turn_no"], t["mode"], t["player_input"], t["event_json"],
                    t["narrative"], t["options_json"], t["deltas_json"], t["state_snapshot_json"], t["created_at"],
                ),
            )
        for n in conn.execute("SELECT * FROM npcs WHERE session_id = ?", (session_id,)).fetchall():
            conn.execute(
                """
                INSERT INTO npcs (id, session_id, name, role, speaking_style, micro_status, attitude, lock_level, knows_json, memoir, updated_turn)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    n["id"], new_id, n["name"], n["role"], n["speaking_style"], n["micro_status"],
                    n["attitude"], n["lock_level"], n["knows_json"], n["memoir"], n["updated_turn"],
                ),
            )
    return _load_session_bundle(new_id) or {}


@router.get("/api/v2/sessions/{session_id}/export/novel")
def export_novel_md(session_id: str) -> PlainTextResponse:
    """Export the session as a clean, book-ready webnovel Markdown manuscript."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    md = format_novel_markdown(bundle)
    return PlainTextResponse(content=md, media_type="text/markdown; charset=utf-8")



class ChapterSumReq(BaseModel):
    interval: int = 10
    provider: str | None = None



@router.post("/api/v2/sessions/{session_id}/chapters/summarize")
async def api_summarize_chapter(session_id: str, req: ChapterSumReq) -> dict[str, Any]:
    """Condense recent unsummarized turns into a structured Chapter Summary (configurable interval)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    chapters = state.setdefault("chapters", [])
    interval = max(3, min(30, int(req.interval or 10)))
    covered = sum(int(c.get("count") or interval) for c in chapters)
    turns = bundle["turns"]
    slice_turns = turns[covered : covered + interval] if covered < len(turns) else turns[-interval:]
    if not slice_turns:
        raise HTTPException(400, "暂无可总结的回合")
    ch = await summarize_chapter(
        chapter_no=len(chapters) + 1,
        turns_slice=slice_turns,
        world_name=bundle["world_name"],
        provider=req.provider,
    )
    ch["count"] = len(slice_turns)
    chapters.append(ch)
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?",
            (dumps(state), utcnow_iso(), session_id),
        )
    return {"ok": True, "chapter": ch, "state": state}



class TravelReq(BaseModel):
    target_name: str


class EndingReq(BaseModel):
    provider: str | None = None


class MechanicsUpdateReq(BaseModel):
    solo_mode: bool | None = None
    clue_board: bool | None = None
    travel_encounters: bool | None = None
    post_combat_loot: bool | None = None
    auto_chapter_interval: int | None = None
    world_sim_interval: int | None = None


class ImportModuleReq(BaseModel):
    module: dict[str, Any]



@router.post("/api/v2/sessions/{session_id}/travel")
def api_roll_travel(session_id: str, req: TravelReq) -> dict[str, Any]:
    """Roll a danger-adaptive Travel Event when moving to another map node."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    state = bundle["state"]
    mech = bundle["intent"].get("mechanics") or {}
    node = next((n for n in (state.get("map_nodes") or []) if n.get("name") == req.target_name), {"name": req.target_name, "danger": "警戒"})
    if mech.get("travel_encounters", True):
        ev = roll_travel_event(node, state.get("world_time"))
    else:
        ev = {"kind": "smooth", "label": "顺利抵达", "prompt_note": "沿途平安抵达目的地。"}
    return {"ok": True, "event": ev}


@router.post("/api/v2/sessions/{session_id}/ending/evaluate")
async def api_evaluate_ending(session_id: str, req: EndingReq) -> dict[str, Any]:
    """Evaluate campaign history & generate a tailored webnovel Finale, Character Fates & Achievements."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    ending = await evaluate_campaign_ending(bundle=bundle, provider=req.provider)
    state = bundle["state"]
    state["ending"] = ending
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET state_json = ?, updated_at = ? WHERE id = ?", (dumps(state), utcnow_iso(), session_id))
    return {"ok": True, "ending": ending, "state": state}


@router.patch("/api/v2/sessions/{session_id}/mechanics")
def api_update_mechanics(session_id: str, req: MechanicsUpdateReq) -> dict[str, Any]:
    """Update adaptive campaign mechanics toggles (Solo Mode, Clue Board, Travel Events, Loot, Auto-Chapter Interval)."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    intent = bundle["intent"]
    mech = intent.setdefault("mechanics", {
        "solo_mode": False,
        "clue_board": True,
        "travel_encounters": True,
        "post_combat_loot": True,
        "auto_chapter_interval": 10,
    })
    for field in ("solo_mode", "clue_board", "travel_encounters", "post_combat_loot", "auto_chapter_interval", "world_sim_interval"):
        val = getattr(req, field)
        if val is not None:
            mech[field] = val
    with get_conn() as conn:
        conn.execute("UPDATE sessions SET intent_json = ?, updated_at = ? WHERE id = ?", (dumps(intent), utcnow_iso(), session_id))
    return {"ok": True, "intent": intent}



@router.get("/api/v2/sessions/{session_id}/export/module")
def api_export_module(session_id: str) -> dict[str, Any]:
    """Export a clean, portable Campaign Module Pack JSON."""
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    return build_campaign_module(bundle)


@router.post("/api/v2/sessions/import-module")
def api_import_module(req: ImportModuleReq) -> dict[str, Any]:
    """Import a Campaign Module Pack JSON and spin up a fresh playable session in 1 click."""
    mod = req.module or {}
    if mod.get("format") != "wuji_campaign_module_v2" or not isinstance(mod.get("starting_state"), dict):
        raise HTTPException(400, "无效的无界 2.0 跑团模组包格式")
    sid = uuid.uuid4().hex[:16]
    now = utcnow_iso()
    st = mod["starting_state"]
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO sessions (id, title, world_id, world_name, pace, narrative_style, turn_no, intent_json, state_json, clocks_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
            """,
            (
                sid,
                str(mod.get("title") or "导入模组")[:64],
                str(mod.get("world_id") or "custom"),
                str(mod.get("world_name") or "自定义世界"),
                str(mod.get("pace") or "medium"),
                str(mod.get("narrative_style") or "webnovel"),
                dumps(mod.get("intent") or {}),
                dumps(st),
                dumps(mod.get("clocks") or []),
                now,
                now,
            ),
        )
        for n in (mod.get("npcs") or []):
            conn.execute(
                """
                INSERT INTO npcs (id, session_id, name, role, speaking_style, micro_status, attitude, lock_level, knows_json, memoir, updated_turn)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    str(n.get("id") or f"npc_{uuid.uuid4().hex[:5]}"), sid, str(n.get("name") or "NPC")[:30],
                    str(n.get("role") or "")[:30], str(n.get("speaking_style") or "")[:40],
                    str(n.get("micro_status") or "在场")[:20], int(n.get("attitude") or 0),
                    str(n.get("lock_level") or "profile"), dumps(n.get("knows") or []), str(n.get("memoir") or ""),
                ),
            )
    return _load_session_bundle(sid) or {}


class CustomStyleCreateReq(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    sample: str = Field(..., min_length=20, max_length=1000)
    style: str = "lightnovel"
    scene: str = "any"
    tags: list[str] = Field(default_factory=list)
    rhythm: list[str] = Field(default_factory=list)


class BindStyleReq(BaseModel):
    style_exemplar_id: str = ""
    custom_style_name: str = ""
    custom_style_sample: str = ""


@router.get("/api/v2/styles")
def api_list_styles() -> dict[str, Any]:
    return {"items": list_all_styles()}


@router.post("/api/v2/styles")
def api_create_style(req: CustomStyleCreateReq) -> dict[str, Any]:
    item = add_custom_style(
        name=req.name,
        sample=req.sample,
        style=req.style,
        scene=req.scene,
        tags=req.tags,
        rhythm=req.rhythm,
    )
    return {"ok": True, "item": item, "items": list_all_styles()}


@router.delete("/api/v2/styles/{style_id}")
def api_delete_style(style_id: str) -> dict[str, Any]:
    ok = delete_custom_style(style_id)
    if not ok:
        raise HTTPException(404, "未找到该自定义文风（内置文风不可删除）")
    return {"ok": True, "items": list_all_styles()}


@router.post("/api/v2/sessions/{session_id}/style-exemplar")
def api_bind_session_style(session_id: str, req: BindStyleReq) -> dict[str, Any]:
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    intent = bundle["intent"]
    intent["style_exemplar_id"] = req.style_exemplar_id.strip()
    intent["custom_style_name"] = req.custom_style_name.strip()[:40]
    intent["custom_style_sample"] = req.custom_style_sample.strip()[:1000]
    with get_conn() as conn:
        conn.execute(
            "UPDATE sessions SET intent_json = ?, updated_at = ? WHERE id = ?",
            (dumps(intent), utcnow_iso(), session_id),
        )
    return {"ok": True, "intent": intent}


