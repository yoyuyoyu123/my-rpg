"""Wuji 2.0 SQLite-Backed Webnovel Blueprint Database & 4-Stage Loop Engine.

- Persists 20+ Chinese/Japanese webnovel structural blueprints in SQLite (`webnovel_blueprints` table).
- Automatically cross-indexes matching real works from the 551-work `research_db.json` into each blueprint
  (`linked_works_json`) so the GM sees both deterministic 4-stage beats AND real classic work patterns.
- Supports live SQLite search/filter, custom user blueprint creation/deletion, and zero-latency auto-matching.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from app.db import dumps, get_conn, init_db, loads, utcnow_iso
from app.research_loader import load_research_works

BLUEPRINTS_SEED_PATH = Path(__file__).resolve().parents[1] / "data" / "webnovel_blueprints.json"

STAGE_ORDER = ("buildup", "obstacle", "payoff", "upgrade")
OBSTACLE_HINTS = ("冲突", "挑衅", "围攻", "危机", "查案", "调查", "潜入", "对质", "试炼", "比武", "袭击", "踢馆", "陷害")
PAYOFF_HINTS = ("反击", "底牌", "大招", "打脸", "破案", "突破", "斩", "碾压", "揭穿", "秒杀", "爆兵", "摊牌", "翻盘")

_SEEDED_ONCE = False


def _link_research_works(match_tags: list[str], references: list[str], limit: int = 5) -> list[dict[str, str]]:
    """Cross-indexes real works from the 551-work research_db.json for this blueprint."""
    works = load_research_works()
    if not works:
        return []
    tag_set = {str(t).strip().lower() for t in match_tags if str(t).strip()}
    ref_set = {str(r).strip().lower() for r in references if str(r).strip()}
    scored: list[tuple[int, dict[str, Any]]] = []
    for w in works:
        title = str(w.get("title") or "")
        w_tags = {str(t).strip().lower() for t in (w.get("canonical_tags") or []) + (w.get("raw_tags") or [])}
        blob = f"{title} {w.get('protagonist_role', '')} {w.get('narrative_features', '')}".lower()
        score = 0
        for ref in ref_set:
            if ref and (ref in title.lower() or title.lower() in ref):
                score += 20
        score += len(tag_set & w_tags) * 4
        for t in tag_set:
            if len(t) >= 2 and t in blob:
                score += 1
        if score >= 4:
            scored.append((score, w))
    scored.sort(key=lambda x: x[0], reverse=True)
    out: list[dict[str, str]] = []
    seen_titles: set[str] = set()
    for _, w in scored:
        title = str(w.get("title") or "").strip()
        if not title or title in seen_titles:
            continue
        seen_titles.add(title)
        out.append({
            "title": title[:40],
            "region": str(w.get("region") or ""),
            "protagonist_role": str(w.get("protagonist_role") or "")[:90],
            "narrative_features": str(w.get("narrative_features") or "")[:120],
        })
        if len(out) >= limit:
            break
    return out


def ensure_blueprints_seeded(force: bool = False) -> int:
    """Idempotently seeds/upserts all builtin blueprints into SQLite with 551-work cross-indexing."""
    global _SEEDED_ONCE
    if _SEEDED_ONCE and not force:
        return 0
    init_db()
    if not BLUEPRINTS_SEED_PATH.exists():
        _SEEDED_ONCE = True
        return 0
    try:
        seeds = json.loads(BLUEPRINTS_SEED_PATH.read_text(encoding="utf-8"))
    except Exception:
        _SEEDED_ONCE = True
        return 0

    now = utcnow_iso()
    inserted = 0
    with get_conn() as conn:
        existing_ids = {
            r["id"] for r in conn.execute("SELECT id FROM webnovel_blueprints WHERE builtin = 1").fetchall()
        }
        for bp in seeds:
            if not isinstance(bp, dict) or not bp.get("id"):
                continue
            bp_id = str(bp["id"]).strip()
            if bp_id in existing_ids and not force:
                continue
            linked = _link_research_works(bp.get("match_tags") or [], bp.get("references") or [], limit=5)
            conn.execute(
                """
                INSERT INTO webnovel_blueprints (
                    id, name, category, region, icon, summary,
                    references_json, match_worlds_json, match_tags_json,
                    stages_json, anti_patterns_json, linked_works_json,
                    builtin, usage_count, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    category=excluded.category,
                    region=excluded.region,
                    icon=excluded.icon,
                    summary=excluded.summary,
                    references_json=excluded.references_json,
                    match_worlds_json=excluded.match_worlds_json,
                    match_tags_json=excluded.match_tags_json,
                    stages_json=excluded.stages_json,
                    anti_patterns_json=excluded.anti_patterns_json,
                    linked_works_json=excluded.linked_works_json,
                    updated_at=excluded.updated_at
                """,
                (
                    bp_id,
                    str(bp.get("name") or bp_id)[:40],
                    str(bp.get("category") or "通用经典")[:20],
                    str(bp.get("region") or "中日经典")[:20],
                    str(bp.get("icon") or "📖")[:8],
                    str(bp.get("summary") or "")[:200],
                    dumps(bp.get("references") or []),
                    dumps(bp.get("match_worlds") or []),
                    dumps(bp.get("match_tags") or []),
                    dumps(bp.get("stages") or {}),
                    dumps(bp.get("anti_patterns") or []),
                    dumps(linked),
                    now,
                    now,
                ),
            )
            inserted += 1
    _SEEDED_ONCE = True
    return inserted


def _row_to_blueprint(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "region": row["region"],
        "icon": row["icon"],
        "summary": row["summary"],
        "references": loads(row["references_json"], []),
        "match_worlds": loads(row["match_worlds_json"], []),
        "match_tags": loads(row["match_tags_json"], []),
        "stages": loads(row["stages_json"], {}),
        "anti_patterns": loads(row["anti_patterns_json"], []),
        "linked_works": loads(row["linked_works_json"], []),
        "builtin": bool(row["builtin"]),
        "usage_count": int(row["usage_count"] or 0),
    }


def load_blueprints() -> list[dict[str, Any]]:
    ensure_blueprints_seeded()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM webnovel_blueprints ORDER BY builtin ASC, usage_count DESC, category ASC, name ASC"
        ).fetchall()
    return [_row_to_blueprint(r) for r in rows]


def query_blueprints(q: str = "", category: str = "", region: str = "") -> list[dict[str, Any]]:
    """SQLite-backed search & filter across builtin + user-created blueprints."""
    ensure_blueprints_seeded()
    all_bps = load_blueprints()
    q_low = str(q or "").strip().lower()
    cat = str(category or "").strip()
    reg = str(region or "").strip()
    out: list[dict[str, Any]] = []
    for bp in all_bps:
        if cat and bp.get("category") != cat:
            continue
        if reg and bp.get("region") != reg:
            continue
        if q_low:
            hay = " ".join([
                bp.get("name", ""),
                bp.get("category", ""),
                bp.get("summary", ""),
                " ".join(bp.get("references") or []),
                " ".join(bp.get("match_tags") or []),
                " ".join(w.get("title", "") for w in (bp.get("linked_works") or [])),
            ]).lower()
            if q_low not in hay:
                continue
        out.append(bp)
    return out


def list_blueprints_summary(q: str = "", category: str = "", region: str = "") -> list[dict[str, Any]]:
    """Returns rich summary cards for the Session Zero Blueprint Browser."""
    return [
        {
            "id": bp["id"],
            "name": bp["name"],
            "category": bp.get("category", "通用经典"),
            "region": bp.get("region", "中日经典"),
            "icon": bp.get("icon", "📖"),
            "references": bp.get("references") or [],
            "summary": bp.get("summary", ""),
            "stages": {
                k: (v.get("label") if isinstance(v, dict) else "")
                for k, v in (bp.get("stages") or {}).items()
            },
            "linked_works_count": len(bp.get("linked_works") or []),
            "linked_works": (bp.get("linked_works") or [])[:3],
            "builtin": bool(bp.get("builtin", True)),
            "usage_count": int(bp.get("usage_count") or 0),
        }
        for bp in query_blueprints(q=q, category=category, region=region)
    ]


def get_blueprint(blueprint_id: str) -> dict[str, Any] | None:
    bid = str(blueprint_id or "").strip()
    if not bid:
        return None
    ensure_blueprints_seeded()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM webnovel_blueprints WHERE id = ?", (bid,)).fetchone()
    return _row_to_blueprint(row) if row else None


def create_custom_blueprint(
    *,
    name: str,
    category: str = "自定义流派",
    region: str = "自定义",
    icon: str = "✨",
    summary: str = "",
    references: list[str] | None = None,
    match_worlds: list[str] | None = None,
    match_tags: list[str] | None = None,
    buildup: str = "",
    obstacle: str = "",
    payoff: str = "",
    upgrade: str = "",
    anti_patterns: list[str] | None = None,
) -> dict[str, Any]:
    """Persists a new user-authored blueprint into SQLite and auto-links 551-work research matches."""
    ensure_blueprints_seeded()
    bp_id = f"custom_{uuid.uuid4().hex[:10]}"
    clean_name = name.strip()[:40] or "自定义网文蓝图"
    refs = [str(x).strip()[:30] for x in (references or []) if str(x).strip()][:8]
    tags = [str(x).strip()[:24] for x in (match_tags or []) if str(x).strip()][:12]
    worlds = [str(x).strip()[:20] for x in (match_worlds or []) if str(x).strip()][:8]
    antis = [str(x).strip()[:80] for x in (anti_patterns or []) if str(x).strip()][:5]
    stages = {
        "buildup": {
            "label": "发育蓄势",
            "adjudicator": buildup.strip()[:220] or f"【{clean_name}·发育期】推进核心成长与资源积累。",
            "writer": buildup.strip()[:160] or "写出扎实的成长细节与伏笔铺垫。",
        },
        "obstacle": {
            "label": "遇阻承压",
            "adjudicator": obstacle.strip()[:220] or f"【{clean_name}·遇阻期】给出具体可破局的压力与对手。",
            "writer": obstacle.strip()[:160] or "拉满冲突张力与利害对比。",
        },
        "payoff": {
            "label": "破局爽点",
            "adjudicator": payoff.strip()[:220] or f"【{clean_name}·破局期】兑现主角底牌与爽感反杀。",
            "writer": payoff.strip()[:160] or "干脆利落写出破局高光与旁观者震撼反应。",
        },
        "upgrade": {
            "label": "收获升阶",
            "adjudicator": upgrade.strip()[:220] or f"【{clean_name}·升阶期】消化战果并开启下一阶段更大舞台。",
            "writer": upgrade.strip()[:160] or "结算收获并自然引出下一轮新钩子。",
        },
    }
    linked = _link_research_works(tags + [clean_name], refs, limit=5)
    now = utcnow_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO webnovel_blueprints (
                id, name, category, region, icon, summary,
                references_json, match_worlds_json, match_tags_json,
                stages_json, anti_patterns_json, linked_works_json,
                builtin, usage_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
            """,
            (
                bp_id, clean_name, category.strip()[:20] or "自定义流派", region.strip()[:20] or "自定义",
                icon.strip()[:8] or "✨", summary.strip()[:200] or f"{clean_name}四阶段循环蓝图",
                dumps(refs), dumps(worlds), dumps(tags), dumps(stages), dumps(antis), dumps(linked),
                now, now,
            ),
        )
    return get_blueprint(bp_id) or {}


def delete_custom_blueprint(blueprint_id: str) -> bool:
    ensure_blueprints_seeded()
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM webnovel_blueprints WHERE id = ? AND builtin = 0",
            (str(blueprint_id or "").strip(),),
        )
    return cur.rowcount > 0


def increment_blueprint_usage(blueprint_id: str) -> None:
    if not blueprint_id:
        return
    ensure_blueprints_seeded()
    with get_conn() as conn:
        conn.execute(
            "UPDATE webnovel_blueprints SET usage_count = usage_count + 1, updated_at = ? WHERE id = ?",
            (utcnow_iso(), str(blueprint_id)),
        )


def match_blueprint(intent: dict[str, Any], state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Deterministically selects the best-fit webnovel blueprint from SQLite for this campaign."""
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
    """Initializes state['story_fsm']['arc_loop'] bound to a SQLite webnovel blueprint."""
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
    """Deterministically advances the 4-stage webnovel loop (buildup -> obstacle -> payoff -> upgrade)."""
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
    header = f"📖 网文蓝图库《{bp['name']}》第{cycle}轮 · {stage_label}"
    anti_line = ""
    antis = bp.get("anti_patterns") or []
    if antis:
        anti_line = f"（避坑：{'；'.join(antis[:2])}）"

    # Surface 1 real cross-indexed work from the 551-work DB as concrete structural inspiration
    work_ref_line = ""
    linked = bp.get("linked_works") or []
    if linked:
        pick = linked[(cycle + turn_no) % len(linked)]
        if pick.get("title") and pick.get("narrative_features"):
            work_ref_line = f"\n  ↳ 同流派名作参照《{pick['title']}》：{pick['narrative_features']}"

    adj_note = (
        f"【{header}】{stage_cfg.get('adjudicator', '')}{anti_line}{work_ref_line}"
        if stage_cfg.get("adjudicator")
        else ""
    )
    writer_note = (
        f"【{header}】{stage_cfg.get('writer', '')}{anti_line}"
        if stage_cfg.get("writer")
        else ""
    )

    return {
        "blueprint_id": bp["id"],
        "blueprint_name": bp["name"],
        "cycle": cycle,
        "stage": stage,
        "stage_label": stage_label,
        "adjudicator_note": adj_note,
        "writer_note": writer_note,
    }
