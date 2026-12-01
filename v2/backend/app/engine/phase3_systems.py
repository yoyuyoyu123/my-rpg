"""Phase 3 Adaptive CRPG & Tabletop Systems — Zero Rigid Caps, World-Adaptive.

1. Clue Board & Deduction Engine (`deduce_from_clues` — combine any 2+ clues to crack mysteries).
2. Post-Combat Loot Generator (`generate_combat_loot` — world-adapted spoils after winning an encounter).
3. Travel Encounter Roller (`roll_travel_event` — contextual road event when moving across nodes).
4. Ending Evaluator & Epilogue Generator (`evaluate_campaign_ending` — webnovel finale, character fates & achievements).
5. Campaign Module Pack Builder (`build_campaign_module` — portable tabletop module JSON).
"""
from __future__ import annotations

import json
import re
import secrets
from typing import Any

from app.engine.phase2_systems import detect_currency_key
from app.llm import llm_client


def _extract_json(raw: str) -> Any:
    text = str(raw or "").strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.I)
    if fenced:
        text = fenced.group(1).strip()
    dec = json.JSONDecoder()
    for m in re.finditer(r"[\{\[]", text):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
            return obj
        except json.JSONDecodeError:
            continue
    return None


# ---------------------------------------------------------------------------
# 1. Clue Board & Deduction Engine (Any 2+ clues)
# ---------------------------------------------------------------------------

async def deduce_from_clues(
    *,
    intent: dict[str, Any],
    state: dict[str, Any],
    clues: list[dict[str, Any]],
    hypothesis: str = "",
    check_success: bool = True,
    provider: str | None = None,
) -> dict[str, Any]:
    """Synthesize 2+ clues into a narrative breakthrough (or red herring on failure)."""
    world_name = intent.get("world_name") or "未知世界"
    clue_lines = "\n".join(f"- {c.get('title')}: {c.get('detail', '')}" for c in clues)
    prompt = f"""你是悬疑/跑团推理设计师。在「{world_name}」中，主角将以下线索串联推理：
{clue_lines}
主角猜想：{hypothesis or '试图找出这些线索背后隐藏的共同真相与幕后黑手'}
本次推理检定结果：{'成功（必须推导出极具震撼力的实质真相或隐藏破绽！）' if check_success else '失败（推演出现偏差，但仍发现一个危险的新疑点）'}

只输出合法 JSON：
{{"title":"4-12字推理结论标题","conclusion":"2-3句极具网文高潮感的真相揭露","unlock_location":"可选新解锁地点名(可为空)","new_quest":"可选后续追查任务标题(可为空)","xp_reward":35}}"""

    try:
        raw = await llm_client.complete(
            [{"role": "user", "content": prompt}],
            provider=provider,
            temperature=0.75,
            max_tokens=500,
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, dict) and parsed.get("conclusion"):
            return {
                "title": str(parsed.get("title") or "推理突破")[:28],
                "conclusion": str(parsed["conclusion"]).strip()[:260],
                "unlock_location": str(parsed.get("unlock_location") or "").strip()[:32],
                "new_quest": str(parsed.get("new_quest") or "").strip()[:36],
                "xp_reward": max(0, int(parsed.get("xp_reward") or (35 if check_success else 10))),
            }
    except Exception:
        pass

    return {
        "title": "线索串联·疑云渐散" if check_success else "推理受阻·暗藏疑点",
        "conclusion": f"把「{'、'.join(c.get('title','') for c in clues[:3])}」拼在一起，你隐约察觉背后有一只无形推手正在引导局势。",
        "unlock_location": "",
        "new_quest": "",
        "xp_reward": 30 if check_success else 10,
    }


# ---------------------------------------------------------------------------
# 2. Post-Combat Loot Generator (World-Adaptive)
# ---------------------------------------------------------------------------

def generate_combat_loot(state: dict[str, Any], encounter_name: str, enemy_names: list[str]) -> dict[str, Any]:
    """Generate adaptive post-combat spoils scaled to protagonist level & world currency."""
    cur_key = detect_currency_key(state)
    lvl = max(1, int(state.get("level") or 1))
    currency_gain = (secrets.randbelow(8) + 5) * lvl
    xp_gain = 30 * max(1, len(enemy_names))
    e_label = enemy_names[0] if enemy_names else "败敌"
    items = [
        {
            "id": f"loot_{secrets.token_hex(3)}",
            "name": f"{e_label}的遗留战利品",
            "category": "战利品",
            "quantity": 1,
            "check_bonus": 2 + lvl,
            "armor": 0,
            "trait": "[战利凭证]",
            "description": f"在「{encounter_name}」战后从{e_label}身上搜出的紧俏物资，可穿戴、改装或交易。",
        }
    ]
    return {
        "encounter_name": encounter_name,
        "currency_key": cur_key,
        "currency_amount": currency_gain,
        "xp_gain": xp_gain,
        "items": items,
    }


# ---------------------------------------------------------------------------
# 3. Travel Encounter Roller (Danger-Adaptive)
# ---------------------------------------------------------------------------

def roll_travel_event(target_node: dict[str, Any], world_time: dict[str, Any] | None = None) -> dict[str, Any]:
    """Roll a concise, narrative-enriching road event when moving to another map node."""
    danger = str(target_node.get("danger") or "警戒")
    period = str((world_time or {}).get("period") or "黄昏")
    r = secrets.randbelow(100) + 1
    if danger == "安全":
        return {"kind": "smooth", "label": "一路顺遂", "prompt_note": "沿途平安抵达，顺便听到几句当地最新风声。"}
    if danger == "危险" or period == "深夜":
        if r <= 35:
            return {"kind": "ambush", "label": "⚠️ 路途伏击/危机", "prompt_note": "半路遭遇突发伏击或地形险情，需立刻应对！"}
        if r <= 65:
            return {"kind": "discovery", "label": "🔍 路途线索/遗迹", "prompt_note": "沿途意外发现一处被人忽略的痕迹、残骸或密信线索。"}
        if r <= 85:
            return {"kind": "merchant", "label": "🏪 偶遇行商/怪客", "prompt_note": "半途撞见一名神秘行商或独行怪客，或许能换到紧俏情报或奇物。"}
        return {"kind": "smooth", "label": "潜行穿过险地", "prompt_note": "你凭着警惕有惊无险地穿过危险地带，顺利抵达。"}
    # 警戒
    if r <= 20:
        return {"kind": "ambush", "label": "⚠️ 巡逻/摩擦", "prompt_note": "途中撞上巡逻队或敌对势力盘查，气氛骤然紧张。"}
    if r <= 55:
        return {"kind": "discovery", "label": "🔍 意外发现", "prompt_note": "沿途留意到一个反常的细节或可疑人物的踪迹。"}
    return {"kind": "smooth", "label": "顺利抵达", "prompt_note": "顺利抵达目的地，沿途观察到当地的微妙动向。"}


# ---------------------------------------------------------------------------
# 4. Ending Evaluator & Webnovel Epilogue Generator
# ---------------------------------------------------------------------------

async def evaluate_campaign_ending(
    *,
    bundle: dict[str, Any],
    provider: str | None = None,
) -> dict[str, Any]:
    """Generate a tailored webnovel finale, character epilogues & earned achievements."""
    state = bundle.get("state") or {}
    intent = bundle.get("intent") or {}
    prof = state.get("profile") or {}
    quests = state.get("quests") or []
    done_q = [q["title"] for q in quests if q.get("status") == "done"]
    active_q = [q["title"] for q in quests if q.get("status") == "active"]
    factions = state.get("factions") or []
    companions = state.get("companions") or []
    chron = (state.get("chronicle") or [])[-8:]
    hidden_endings = intent.get("hidden_endings") or []
    solo = bool((intent.get("mechanics") or {}).get("solo_mode"))

    prompt = f"""你是顶级网文与 CRPG 结局编剧。请为这局「{bundle.get('world_name')}」撰写极具仪式感与余韵的「结团终章与人物归宿」！
【主角】{state.get('name')}（{state.get('identity')}）· Lv.{state.get('level', 1)} · 阵营：{prof.get('alignment', '中立善良')} · {'独行侠' if solo or not companions else '同行队友：' + '、'.join(c['name'] for c in companions)}
【已完结任务】{'、'.join(done_q) or '无'}
【未竟悬念】{'、'.join(active_q) or '无'}
【阵营声望】{json.dumps(factions, ensure_ascii=False)}
【重大因果编年史】{'；'.join(chron) or '一路披荆斩棘'}
【开局预设隐藏结局参考】{'；'.join(hidden_endings) or '自由演化'}

只输出合法 JSON：
{{"ending_title":"结局称号(6-14字)","ending_grade":"S / A / B / 隐藏真结局","epilogue":"250-400字极具文学感染力的网文终章尾声，收束主角命运与世界格局","character_fates":[{{"name":"人物名","fate":"1-2句后续归宿"}}],"achievements":["成就勋章1","成就勋章2","成就勋章3"]}}"""

    try:
        raw = await llm_client.complete(
            [{"role": "user", "content": prompt}],
            provider=provider,
            temperature=0.8,
            max_tokens=1100,
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, dict) and parsed.get("epilogue"):
            return {
                "ending_title": str(parsed.get("ending_title") or "尘埃落定")[:32],
                "ending_grade": str(parsed.get("ending_grade") or "A")[:16],
                "epilogue": str(parsed["epilogue"]).strip()[:900],
                "character_fates": parsed.get("character_fates") if isinstance(parsed.get("character_fates"), list) else [],
                "achievements": [str(a)[:32] for a in (parsed.get("achievements") or [])[:6]],
            }
    except Exception:
        pass

    return {
        "ending_title": f"{state.get('name', '旅者')}的传奇终章",
        "ending_grade": "A",
        "epilogue": f"历经 {len(bundle.get('turns') or [])} 幕风云起伏，{state.get('name')}在「{bundle.get('world_name')}」留下了难以磨灭的印记。旧的秩序已然改写，而关于你的传说才刚刚开始在街头巷尾流传。",
        "character_fates": [{"name": c["name"], "fate": "与你并肩走过这段风云岁月，各自奔赴新的前程。"} for c in companions],
        "achievements": ["步步为营", "命运破局者", f"历经 {len(bundle.get('turns') or [])} 幕"],
    }


# ---------------------------------------------------------------------------
# 5. Portable Campaign / Module Pack Builder
# ---------------------------------------------------------------------------

def build_campaign_module(bundle: dict[str, Any]) -> dict[str, Any]:
    """Export a clean, reusable tabletop Campaign Module JSON (no turn history bloat)."""
    state = bundle.get("state") or {}
    intent = bundle.get("intent") or {}
    return {
        "format": "wuji_campaign_module_v2",
        "title": bundle.get("title") or "自定义跑团模组",
        "world_id": bundle.get("world_id") or "custom",
        "world_name": bundle.get("world_name") or "自定义世界",
        "pace": bundle.get("pace") or "medium",
        "narrative_style": bundle.get("narrative_style") or "webnovel",
        "intent": intent,
        "starting_state": {
            "name": state.get("name", "旅者"),
            "identity": state.get("identity", ""),
            "location": state.get("location", ""),
            "attrs": state.get("attrs") or {},
            "resources": state.get("resources") or {},
            "resource_caps": state.get("resource_caps") or {},
            "inventory": state.get("inventory") or [],
            "skills": state.get("skills") or [],
            "talents": state.get("talents") or [],
            "profile": state.get("profile") or {},
            "world_time": state.get("world_time") or {"day": 1, "period": "黄昏", "weather": "阴云"},
            "map_nodes": state.get("map_nodes") or [],
            "quests": state.get("quests") or [],
            "clues": state.get("clues") or [],
            "factions": state.get("factions") or [],
        },
        "clocks": bundle.get("clocks") or [],
        "npcs": bundle.get("npcs") or [],
    }
