"""Wuji 2.0 FastAPI Entrypoint — Core Session & Streaming Turn API + Modular Domain Routers."""
from __future__ import annotations

import hashlib
import hmac
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import V2_STATIC_DIR, settings
from app.db import dumps, get_conn, init_db, utcnow_iso
from app.engine.migration_fsm import default_origin_location, is_detailed_crossing
from app.engine.naming import generate_world_name
from app.engine.session_zero import generate_anchor_cards
from app.engine.turn_loop import _load_session_bundle, run_turn_stream
from app.engine.v1_assets import get_world_state_schema, sample_orthogonal_recipe
from app.engine.webnovel_blueprints import (
    create_custom_blueprint,
    delete_custom_blueprint,
    ensure_blueprints_seeded,
    corpus_works,
    get_blueprint,
    increment_blueprint_usage,
    list_blueprints_summary,
    load_trope_atoms,
)
from app.llm import PROVIDERS, get_api_key, llm_client
from app.research_loader import load_research_works, load_worlds
from app.routers.campaign_router import router as campaign_router
from app.routers.tabletop_router import router as tabletop_router
from app.routers.workshop_router import router as workshop_router
from app.routers.world_router import router as world_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    ensure_blueprints_seeded()
    yield
    await llm_client.close()


app = FastAPI(title="无界 RPG 2.0 引擎", version="2.0.0-alpha", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_AUTH_COOKIE_NAME = "wuji_auth"
_AUTH_PUBLIC_PATHS = {"/api/v2/health", "/api/v2/auth/status", "/api/v2/auth/login", "/api/v2/auth/logout"}


def _expected_auth_token() -> str:
    pw = (settings.wuji_access_password or "").strip()
    if not pw:
        return ""
    return hmac.new(pw.encode("utf-8"), b"wuji-rpg-v2-access-token", hashlib.sha256).hexdigest()


def _is_authenticated(request: Request) -> bool:
    expected = _expected_auth_token()
    if not expected:
        return True
    token = request.headers.get("X-Wuji-Token") or request.cookies.get(_AUTH_COOKIE_NAME) or ""
    return bool(token) and hmac.compare_digest(token, expected)


@app.middleware("http")
async def access_password_middleware(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or not path.startswith("/api/v2") or path in _AUTH_PUBLIC_PATHS:
        return await call_next(request)
    if not _is_authenticated(request):
        return JSONResponse(status_code=401, content={"detail": "需要访问口令", "auth_required": True})
    return await call_next(request)


class AuthLoginReq(BaseModel):
    password: str = Field(..., min_length=1, max_length=256)


@app.get("/api/v2/auth/status")
def auth_status(request: Request) -> dict[str, Any]:
    required = bool((settings.wuji_access_password or "").strip())
    return {"auth_required": required, "authenticated": _is_authenticated(request)}


@app.post("/api/v2/auth/login")
def auth_login(req: AuthLoginReq, response: Response) -> dict[str, Any]:
    pw = (settings.wuji_access_password or "").strip()
    if not pw:
        return {"ok": True, "auth_required": False, "token": ""}
    if not hmac.compare_digest(req.password.strip(), pw):
        raise HTTPException(401, "访问口令错误")
    token = _expected_auth_token()
    response.set_cookie(
        key=_AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=30 * 24 * 3600,
    )
    return {"ok": True, "auth_required": True, "token": token}


@app.post("/api/v2/auth/logout")
def auth_logout(response: Response) -> dict[str, Any]:
    response.delete_cookie(key=_AUTH_COOKIE_NAME)
    return {"ok": True}


app.include_router(world_router)
app.include_router(tabletop_router)
app.include_router(workshop_router)
app.include_router(campaign_router)


class SessionZeroReq(BaseModel):
    world_id: str = "wuxia"
    world_name: str = ""
    preset_id: str = ""
    protagonist_name: str = ""
    tone: str = ""
    selected_tags: list[str] = Field(default_factory=list)
    narrative_structure: dict[str, str] = Field(default_factory=dict)
    world_builder: dict[str, str] = Field(default_factory=dict)
    identity_map: dict[str, str] = Field(default_factory=dict)
    opening_mode: str = ""
    custom_brief: str = ""
    entry_mode: str = "native"  # native | trans | game
    start_mode: str = "fresh"  # fresh | preset
    isekai_trope: str = ""  # "" | underworld | goddess | summon | world_voice | game_shutdown
    crossing_mode: str = "detailed"  # detailed (start in real modern world) | fast (drop directly)
    blueprint_id: str = ""  # optional webnovel structural blueprint id
    rating: str = ""  # 清水向 | 普通向 | 成熟向 | 不设限
    pace: str = "medium"
    provider: str | None = None
    model: str | None = None


class CreateSessionReq(BaseModel):
    world_id: str
    world_name: str
    custom_brief: str = ""
    entry_mode: str = "native"
    start_mode: str = "fresh"
    isekai_trope: str = ""
    crossing_mode: str = "detailed"
    blueprint_id: str = ""
    tone: str = ""
    rating: str = ""
    recipe: dict[str, str] = Field(default_factory=dict)
    pace: str = "medium"
    narrative_style: str = "webnovel"
    narrative_structure: dict[str, str] = Field(default_factory=dict)
    world_builder: dict[str, str] = Field(default_factory=dict)
    identity_map: dict[str, str] = Field(default_factory=dict)
    selected_tags: list[str] = Field(default_factory=list)
    custom_attrs: dict[str, int] = Field(default_factory=dict)
    solo_mode: bool = False
    ruleset_id: str = "wuji_hybrid"
    alignment: str = "中立善良"
    flaw: str = ""
    card: dict[str, Any]


class TurnStreamReq(BaseModel):
    input: str = Field(..., min_length=1, max_length=2000)
    mode: str = "action"  # action | intent
    style: str | None = None
    temperature: float | None = None
    enable_checks: bool = True
    pacing_speed: str = "fast"
    provider: str | None = None
    model: str | None = None




@app.get("/api/v2/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "version": "2.0.0-alpha",
        "worlds": len(load_worlds()),
        "research_works": len(load_research_works()),
        "providers": [
            {"id": p.id, "label": p.label, "default_model": p.default_model, "configured": (not p.requires_key) or bool(get_api_key(p.id))}
            for p in PROVIDERS.values()
        ],
    }


@app.get("/api/v2/worlds")
def list_worlds() -> list[dict[str, Any]]:
    return [
        {
            "id": w["id"],
            "name": w["name"],
            "family": w["family"],
            "color": w["color"],
            "skill_label": w["skill_label"],
            "card": w["card"],
            "presets": w["presets"],
            "daily": w.get("daily") or [],
            "schema": get_world_state_schema(w["id"]),
        }
        for w in load_worlds()
    ]


@app.get("/api/v2/ontology")
def get_ontology() -> dict[str, Any]:
    """Exposes the full 17-dimension, 688-tag research ontology for Session Zero customization."""
    from app.config import REPO_ROOT
    import json
    ont_path = REPO_ROOT / "research" / "tag_ontology.json"
    if not ont_path.exists():
        return {"categories": []}
    return json.loads(ont_path.read_text(encoding="utf-8"))


class RandomNameReq(BaseModel):
    world_id: str = "fantasy"
    world_name: str = ""
    provider: str | None = None


class CreateBlueprintReq(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    category: str = "自定义流派"
    region: str = "自定义"
    icon: str = "✨"
    summary: str = ""
    references: list[str] = Field(default_factory=list)
    match_worlds: list[str] = Field(default_factory=list)
    match_tags: list[str] = Field(default_factory=list)
    buildup: str = ""
    obstacle: str = ""
    payoff: str = ""
    upgrade: str = ""
    anti_patterns: list[str] = Field(default_factory=list)


@app.get("/api/v2/blueprints")
def list_blueprints(q: str = "", category: str = "", region: str = "") -> list[dict[str, Any]]:
    return list_blueprints_summary(q=q, category=category, region=region)


@app.post("/api/v2/blueprints")
def api_create_blueprint(req: CreateBlueprintReq) -> dict[str, Any]:
    return create_custom_blueprint(
        name=req.name,
        category=req.category,
        region=req.region,
        icon=req.icon,
        summary=req.summary,
        references=req.references,
        match_worlds=req.match_worlds,
        match_tags=req.match_tags,
        buildup=req.buildup,
        obstacle=req.obstacle,
        payoff=req.payoff,
        upgrade=req.upgrade,
        anti_patterns=req.anti_patterns,
    )


@app.get("/api/v2/blueprints/{blueprint_id}")
def api_blueprint_detail(blueprint_id: str) -> dict[str, Any]:
    bp = get_blueprint(blueprint_id)
    if not bp:
        raise HTTPException(404, "蓝图不存在")
    keys = ("title", "region", "confidence", "genre_family", "logline", "golden_finger", "opening_hook",
            "reader_promise", "shuang_example", "villain_ladder", "volumes", "map_change_trigger", "pacing",
            "signature_beats", "anti_patterns")
    bp["source_works"] = [{k: w.get(k) for k in keys} for w in corpus_works(bp)]
    return bp


@app.get("/api/v2/trope-atoms")
def api_trope_atoms(kind: str = "") -> list[dict[str, Any]]:
    """拆书套路原子库：golden_finger | opening_hook | shuang | obstacle | npc | chapter_hook | genre_family ..."""
    return load_trope_atoms(kind)


@app.delete("/api/v2/blueprints/{blueprint_id}")
def api_delete_blueprint(blueprint_id: str) -> dict[str, Any]:
    if not delete_custom_blueprint(blueprint_id):
        raise HTTPException(404, "蓝图不存在或为内置蓝图不可删除")
    return {"ok": True}


@app.post("/api/v2/random-name")
async def api_random_name(req: RandomNameReq) -> dict[str, Any]:
    name = await generate_world_name(world_id=req.world_id, world_name=req.world_name, provider=req.provider)
    return {"name": name}


@app.post("/api/v2/session-zero")
async def session_zero(req: SessionZeroReq) -> dict[str, Any]:
    return await generate_anchor_cards(
        world_id=req.world_id,
        world_name=req.world_name,
        preset_id=req.preset_id,
        protagonist_name=req.protagonist_name,
        tone=req.tone,
        selected_tags=req.selected_tags,
        narrative_structure=req.narrative_structure,
        world_builder=req.world_builder,
        identity_map=req.identity_map,
        opening_mode=req.opening_mode,
        custom_brief=req.custom_brief,
        entry_mode=req.entry_mode,
        start_mode=req.start_mode,
        isekai_trope=req.isekai_trope,
        blueprint_id=req.blueprint_id,
        rating=req.rating,
        pace=req.pace,
        provider=req.provider,
        model=req.model,
    )


@app.get("/api/v2/sessions")
def list_sessions() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, title, world_id, world_name, pace, narrative_style, turn_no, updated_at FROM sessions ORDER BY updated_at DESC LIMIT 20"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/v2/sessions")
def create_session(req: CreateSessionReq) -> dict[str, Any]:
    sid = uuid.uuid4().hex[:16]
    card = req.card or {}
    now = utcnow_iso()
    w_schema = get_world_state_schema(req.world_id)
    currency_name = str(card.get("currency_name") or w_schema.get("currency") or "货币")
    currency_amt = max(0, int(card.get("currency_amount") or w_schema.get("currency_amt") or 15))
    skill = card.get("skill")
    skills = [skill] if isinstance(skill, dict) and skill.get("name") else []
    talent = str(card.get("talent") or "").strip()

    target_loc = str(card.get("location") or f"{req.world_name}·起点")
    detailed_crossing = is_detailed_crossing({
        "entry_mode": req.entry_mode,
        "start_mode": req.start_mode,
        "crossing_mode": req.crossing_mode,
    })
    start_loc = default_origin_location(req.isekai_trope, req.entry_mode) if detailed_crossing else target_loc
    native_attrs = {a: 3 for a in (w_schema.get("attrs") or ["体魄", "灵巧", "心智", "社交"])}
    base_attrs = req.custom_attrs if req.custom_attrs else native_attrs
    base_res = dict(w_schema.get("res") or {"生命": 20, "精力": 10})
    base_caps = dict(base_res)
    base_res[currency_name] = currency_amt
    state = {
        "name": str(card.get("protagonist_name") or "无名客"),
        "identity": str(card.get("identity") or "初入此界的旅人"),
        "location": start_loc,
        "attrs": base_attrs,
        "profile": {
            "alignment": req.alignment or "中立善良",
            "high_concept": str(card.get("identity") or ""),
            "flaw": req.flaw or "",
            "ideal": "",
            "bond": "",
            "backstory": "",
        },
        "resources": base_res,
        "resource_caps": base_caps,
        "inventory": card.get("starting_items") or [],
        "skills": skills,
        "talents": [talent] if talent else [],
        "status_tags": [],
        "map_nodes": [
            {"id": "loc_1", "name": start_loc, "desc": "你的起点所在", "danger": "警戒", "visited": True, "connected_to": [f"{req.world_name}·集市/补给点", f"{req.world_name}·外围危险区"]},
            {"id": "loc_2", "name": f"{req.world_name}·集市/补给点", "desc": "打听消息与交易的去处", "danger": "安全", "visited": False, "connected_to": [start_loc]},
            {"id": "loc_3", "name": f"{req.world_name}·外围危险区", "desc": "高风险高回报的探索区域", "danger": "危险", "visited": False, "connected_to": [start_loc]},
        ],
        "quests": [
            {"id": "q_main_0", "title": str(card.get("title") or "站稳脚跟"), "kind": "主线", "status": "active", "next_step": str(card.get("opening_hook") or "")[:60]},
        ],
        "last_check": None,
    }
    recipe = req.recipe or sample_orthogonal_recipe(
        world_id=req.world_id,
        seed_text=f"{sid}|{req.custom_brief}|{card.get('title', '')}",
        user_structure=req.narrative_structure,
        tone=req.tone,
    )
    intent = {
        "world_id": req.world_id,
        "world_name": req.world_name,
        "custom_brief": req.custom_brief,
        "entry_mode": req.entry_mode,
        "start_mode": req.start_mode,
        "isekai_trope": req.isekai_trope,
        "crossing_mode": req.crossing_mode,
        "blueprint_id": req.blueprint_id,
        "pace": req.pace,
        "target_location": target_loc,
        "tone": req.tone,
        "rating": req.rating,
        "recipe": recipe,
        "narrative_structure": {k: v for k, v in (req.narrative_structure or {}).items() if v},
        "world_builder": {k: v for k, v in (req.world_builder or {}).items() if v},
        "identity_map": {k: v for k, v in (req.identity_map or {}).items() if v},
        "selected_tags": req.selected_tags or [],
        "pins": [],
        "lorebook": [],
        "opening_hook": str(card.get("opening_hook") or ""),
        "world_premise": str(card.get("world_premise") or ""),
        "clear_goal": str(card.get("clear_goal") or ""),
        "hidden_endings": card.get("hidden_endings") or [],
        "research_basis": str(card.get("research_basis") or ""),
        "ruleset_id": req.ruleset_id or "wuji_hybrid",
        "mechanics": {
            "solo_mode": bool(req.solo_mode),
            "clue_board": True,
            "travel_encounters": True,
            "post_combat_loot": True,
            "auto_chapter_interval": 10,
            "world_sim_interval": 5,
        },
    }
    clocks = [{"name": "眼前局势推进", "size": 6, "filled": 0}]
    title = f"{req.world_name} · {state['name']}"

    npc_raw = card.get("npc") if isinstance(card.get("npc"), dict) else None
    allow_opening_npc = (not detailed_crossing) and (req.isekai_trope in ("goddess", "summon", "underworld") or req.start_mode == "preset")
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO sessions (id, title, world_id, world_name, pace, narrative_style, turn_no, intent_json, state_json, clocks_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
            """,
            (sid, title, req.world_id, req.world_name, req.pace, req.narrative_style, dumps(intent), dumps(state), dumps(clocks), now, now),
        )
        if allow_opening_npc and npc_raw and npc_raw.get("name"):
            conn.execute(
                """
                INSERT INTO npcs (id, session_id, name, role, speaking_style, micro_status, attitude, lock_level, knows_json, memoir, updated_turn)
                VALUES (?, ?, ?, ?, ?, ?, 0, 'profile', '[]', '', 0)
                """,
                (
                    "npc_0", sid, str(npc_raw["name"])[:30], str(npc_raw.get("role") or "")[:30],
                    str(npc_raw.get("speaking_style") or "")[:40], str(npc_raw.get("micro_status") or "在场")[:20],
                ),
            )
    if req.blueprint_id:
        increment_blueprint_usage(req.blueprint_id)
    return _load_session_bundle(sid) or {}


@app.get("/api/v2/sessions/{session_id}")
def get_session(session_id: str) -> dict[str, Any]:
    bundle = _load_session_bundle(session_id)
    if not bundle:
        raise HTTPException(404, "会话不存在")
    return bundle


@app.post("/api/v2/sessions/{session_id}/turn/stream")
async def turn_stream(session_id: str, req: TurnStreamReq) -> StreamingResponse:
    return StreamingResponse(
        run_turn_stream(
            session_id=session_id,
            player_input=req.input,
            mode=req.mode,
            style=req.style,
            temperature=req.temperature,
            enable_checks=req.enable_checks,
            pacing_speed=req.pacing_speed,
            provider=req.provider,
            model=req.model,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Single-Port Production Static Hosting (serves built v2/frontend/dist) ──
if (V2_STATIC_DIR / "index.html").is_file():
    _assets_dir = V2_STATIC_DIR / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not Found")
        if full_path:
            candidate = (V2_STATIC_DIR / full_path).resolve()
            if candidate.is_file() and candidate.is_relative_to(V2_STATIC_DIR):
                return FileResponse(str(candidate))
        return FileResponse(str(V2_STATIC_DIR / "index.html"))


