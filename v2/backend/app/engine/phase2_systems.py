"""Phase 2 Dynamic CRPG Systems — Zero Hardcoded Content, Configurable Counts.

All generators adapt dynamically to the active world, location, protagonist build, and chronicle:
1. Dynamic Level-Up Perks / Signature Build Traits (`generate_perk_choices`, count configurable 2..6).
2. Dynamic Location-Aware Curio Shop (`generate_shop_stock`, count configurable 2..8) + Bargain Check.
3. Freeform N-Item Crafting & Modification (`craft_items`, accepts 2+ inventory items + player intent).
4. Companion Card Hydration (`ensure_companion_card` — gives any recruited NPC real HP, specialty & assist skill).
5. Long-Range Chapter Summarizer (`summarize_chapter` — condenses turns every N turns to prevent 50+ turn amnesia).
"""
from __future__ import annotations

import json
import re
from typing import Any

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
# 1. Dynamic Level-Up Perks / Signature Traits (Configurable N-choose-1)
# ---------------------------------------------------------------------------

async def generate_perk_choices(
    *,
    intent: dict[str, Any],
    state: dict[str, Any],
    count: int = 3,
    provider: str | None = None,
) -> list[dict[str, Any]]:
    """Generate `count` (2..6) bespoke build perks tailored to world + protagonist + recent deeds."""
    n = max(2, min(6, int(count or 3)))
    world_name = intent.get("world_name") or "未知世界"
    attrs = list((state.get("attrs") or {}).keys())
    skills = [s.get("name") for s in (state.get("skills") or [])]
    talents = state.get("talents") or []
    chron = (state.get("chronicle") or [])[-4:]

    prompt = f"""你是 CRPG 角色构筑设计师。请为当前主角生成 {n} 个风格迥异、极具网文爽感的「升级专长/流派底牌」供玩家 {n} 选 1。
要求：
1. 必须完全贴合世界观「{world_name}」与主角经历，绝不照搬异世界名词。
2. 每个专长既有明确的机制收益（属性+1 或 检定+10 或 护甲+1），也有在剧情中可大放异彩的叙事效果。
3. 不要与已有天赋重复：{', '.join(talents) or '无'}。

主角：{state.get('name')}（{state.get('identity')}）｜Lv.{state.get('level', 1)}
可用属性：{', '.join(attrs)}
已有技能：{', '.join(skills) or '无'}
近期事迹：{'；'.join(chron) or '刚踏上旅途'}

只输出合法 JSON 数组（长度严格为 {n}）：
[{{"name":"专长名(4-8字)","archetype":"流派标签(如:破局/诡道/铁壁/统御)","effect":"一句话机制与叙事效果","attr_bonus":{{"属性名":1}},"check_tag":"触发优势的场景词"}}]"""

    try:
        raw = await llm_client.complete(
            [{"role": "user", "content": prompt}],
            provider=provider,
            temperature=0.85,
            max_tokens=900,
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, dict):
            parsed = parsed.get("perks") or parsed.get("choices") or []
        if isinstance(parsed, list) and len(parsed) >= 2:
            cleaned = []
            for p in parsed[:n]:
                if isinstance(p, dict) and p.get("name"):
                    cleaned.append({
                        "name": str(p["name"]).strip()[:20],
                        "archetype": str(p.get("archetype") or "流派")[:12],
                        "effect": str(p.get("effect") or "关键时刻检定 +10")[:90],
                        "attr_bonus": p.get("attr_bonus") if isinstance(p.get("attr_bonus"), dict) else {},
                        "check_tag": str(p.get("check_tag") or "")[:20],
                    })
            if len(cleaned) >= 2:
                return cleaned
    except Exception:
        pass

    # Clean dynamic fallback scaled to `n`
    first_attr = attrs[0] if attrs else "体魄"
    second_attr = attrs[1] if len(attrs) > 1 else first_attr
    third_attr = attrs[2] if len(attrs) > 2 else first_attr
    pool = [
        {"name": "绝境翻盘手", "archetype": "破局", "effect": f"生命低于半血或孤注一掷时检定+10，{first_attr}+1", "attr_bonus": {first_attr: 1}, "check_tag": "绝境"},
        {"name": "察微知著", "archetype": "洞察", "effect": f"被动洞察更容易触发，谈判与侦查时检定+10，{second_attr}+1", "attr_bonus": {second_attr: 1}, "check_tag": "洞察"},
        {"name": "先声夺人", "archetype": "压场", "effect": f"遭遇战首轮与威慑交锋自动占优，{third_attr}+1", "attr_bonus": {third_attr: 1}, "check_tag": "威慑"},
        {"name": "巧手匠心", "archetype": "改装", "effect": "改装合成与使用随身工具时检定+10，装备词条效果增强", "attr_bonus": {second_attr: 1}, "check_tag": "改装"},
        {"name": "铁血镇场", "archetype": "铁壁", "effect": f"受击专注豁免与死亡豁免占优，{first_attr}+1", "attr_bonus": {first_attr: 1}, "check_tag": "防御"},
        {"name": "人脉通天", "archetype": "社交", "effect": f"商店议价与招募队友更容易成功，{third_attr}+1", "attr_bonus": {third_attr: 1}, "check_tag": "交易"},
    ]
    return pool[:n]


# ---------------------------------------------------------------------------
# 2. Dynamic Location-Aware Curio Shop (Configurable N items)
# ---------------------------------------------------------------------------

def detect_currency_key(state: dict[str, Any]) -> str:
    res = state.get("resources") or {}
    for k in res:
        if k not in ("生命", "气血", "HP", "精力", "体力", "内力", "法力", "理智SAN", "幸运", "激励", "英雄点", "AP行动点", "源力点", "压力", "命运点", "失控值", "意志力", "人性值"):
            return k
    return "货币"


async def generate_shop_stock(
    *,
    intent: dict[str, Any],
    state: dict[str, Any],
    count: int = 4,
    provider: str | None = None,
) -> dict[str, Any]:
    """Generate a bespoke boutique stock of `count` (2..8) narrative-rich items for the current location."""
    n = max(2, min(8, int(count or 4)))
    cur_key = detect_currency_key(state)
    cur_amt = int((state.get("resources") or {}).get(cur_key, 15))
    price_mult = float((state.get("world_economy") or {}).get("price_multiplier") or 1.0)
    world_name = intent.get("world_name") or "未知世界"
    loc = state.get("location") or "集市"

    prompt = f"""你是 CRPG 奇物黑市设计师。主角正在「{world_name} · {loc}」，手头有 {cur_key} {cur_amt}。
请为该地点生成 {n} 件**有故事、有机制词条的精品货物**（拒绝凑数垃圾！价格应与主角当前财力 {cur_amt} 匹配，既有买得起的实用货，也有稍微努努力能拿下的镇店之宝）。

只输出合法 JSON：
{{"shop_name":"店铺/摊位名","keeper":"老板称呼与一句吆喝","items":[{{"id":"sh_1","name":"物品名","category":"武器/护甲/消耗品/奇物/工具","price":10,"check_bonus":5,"armor":0,"trait":"词条如[破甲]/[夜视]/[急救]","description":"1句极具画面感的来历与效用"}}]}}"""

    try:
        raw = await llm_client.complete(
            [{"role": "user", "content": prompt}],
            provider=provider,
            temperature=0.85,
            max_tokens=1000,
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, dict) and isinstance(parsed.get("items"), list) and parsed["items"]:
            items = []
            for idx, it in enumerate(parsed["items"][:n]):
                if isinstance(it, dict) and it.get("name"):
                    items.append({
                        "id": f"sh_{idx + 1}",
                        "name": str(it["name"]).strip()[:28],
                        "category": str(it.get("category") or "奇物")[:12],
                        "price": max(1, round(int(it.get("price") or max(5, cur_amt // 2)) * price_mult)),
                        "check_bonus": max(0, min(15, int(it.get("check_bonus") or 0))),
                        "armor": max(0, min(5, int(it.get("armor") or 0))),
                        "trait": str(it.get("trait") or "")[:24],
                        "description": str(it.get("description") or "")[:90],
                    })
            if items:
                return {
                    "shop_name": str(parsed.get("shop_name") or f"{loc}补给摊")[:24],
                    "keeper": str(parsed.get("keeper") or "掌柜眯眼打量着你")[:50],
                    "currency_key": cur_key,
                    "items": items,
                }
    except Exception:
        pass

    base = max(4, cur_amt // 3)
    fallback_items = [
        {"id": "sh_1", "name": "精工改装刃", "category": "武器", "price": base * 2, "check_bonus": 7, "armor": 0, "trait": "[破甲近战]", "description": "刃口经过二次淬炼，出鞘冷冽沉手。"},
        {"id": "sh_2", "name": "加固防护外衣", "category": "护甲", "price": base * 2, "check_bonus": 0, "armor": 2, "trait": "[护甲减伤]", "description": "内衬多层缓冲垫，能硬吃一记冷枪或暗箭。"},
        {"id": "sh_3", "name": "高效急救包", "category": "消耗品", "price": base, "check_bonus": 0, "armor": 0, "trait": "[战场急救]", "description": "关键时刻快速止血稳住伤势。"},
        {"id": "sh_4", "name": "黑市加密情报卷", "category": "奇物", "price": base + 2, "check_bonus": 5, "armor": 0, "trait": "[先机洞察]", "description": "记载了附近势力的暗桩与秘密通道。"},
        {"id": "sh_5", "name": "便携侦测仪/罗盘", "category": "工具", "price": base + 3, "check_bonus": 6, "armor": 0, "trait": "[暗处侦测]", "description": "能提前察觉埋伏与机关异动。"},
        {"id": "sh_6", "name": "高能引燃器", "category": "工具", "price": base, "check_bonus": 4, "armor": 0, "trait": "[引燃火源]", "description": "可瞬间引爆油面或毒雾制造混乱。"},
    ]
    return {
        "shop_name": f"{loc}·隐秘补给点",
        "keeper": "老板敲了敲柜台：『货真价实，概不赊账。』",
        "currency_key": cur_key,
        "items": fallback_items[:n],
    }


# ---------------------------------------------------------------------------
# 3. Freeform N-Item Crafting & Modification Workshop
# ---------------------------------------------------------------------------

async def craft_items_from_materials(
    *,
    intent: dict[str, Any],
    materials: list[dict[str, Any]],
    goal: str = "",
    provider: str | None = None,
) -> dict[str, Any]:
    """Combine 2+ inventory items into a brand-new item with real mechanical stats & narrative trait."""
    world_name = intent.get("world_name") or "未知世界"
    mat_desc = "、".join(f"{m['name']}({m.get('description') or m.get('category','材料')})" for m in materials)
    prompt = f"""你是 CRPG 装备改装大师。在世界观「{world_name}」中，主角将以下材料进行组合改装：
【投入材料】{mat_desc}
【改装意图】{goal or '结合材料特性打造一件趁手的实用装备或底牌'}

请合成一件极具想象力与网文爽感的新装备，并赋予真实数值与词条。只输出合法 JSON：
{{"name":"成品名(3-10字)","category":"武器/护甲/工具/消耗品/奇物","check_bonus":6,"armor":0,"trait":"词条如[电弧破甲]/[隐蔽奇袭]","description":"1-2句成品外观、工作原理与威力描写"}}"""

    try:
        raw = await llm_client.complete(
            [{"role": "user", "content": prompt}],
            provider=provider,
            temperature=0.8,
            max_tokens=450,
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, dict) and parsed.get("name"):
            return {
                "name": str(parsed["name"]).strip()[:28],
                "category": str(parsed.get("category") or "改装件")[:12],
                "check_bonus": max(2, min(15, int(parsed.get("check_bonus") or 6))),
                "armor": max(0, min(5, int(parsed.get("armor") or 0))),
                "trait": str(parsed.get("trait") or "[手工改装]")[:24],
                "description": str(parsed.get("description") or f"由{mat_desc}改装而成。")[:110],
            }
    except Exception:
        pass

    joined = "+".join(m["name"][:4] for m in materials[:2])
    return {
        "name": f"改装·{joined}器",
        "category": "改装件",
        "check_bonus": 7,
        "armor": 0,
        "trait": "[临场奇谋]",
        "description": f"由{'、'.join(m['name'] for m in materials)}巧手组合改装而成，关键时刻可出奇制胜。",
    }


# ---------------------------------------------------------------------------
# 4. Companion Card Hydration (True CRPG Party Member Stats)
# ---------------------------------------------------------------------------

def ensure_companion_card(npc: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Hydrate a compact, playable Companion Card for any recruited NPC."""
    if existing and existing.get("name") == npc.get("name"):
        existing["attitude"] = int(npc.get("attitude") or 0)
        existing["micro_status"] = npc.get("micro_status") or existing.get("micro_status", "")
        return existing
    role = str(npc.get("role") or "同行者")
    # Infer specialty & assist skill from role
    if any(k in role for k in ("医", "药", "师", "学", "技", "修", "黑客", "研究")):
        spec, assist = "智识", "战场急救 / 精密拆解援护"
    elif any(k in role for k in ("商", "掌柜", "贵", "使", "歌", "探", "线人")):
        spec, assist = "魅力", "话术帮腔 / 情报渠道援护"
    elif any(k in role for k in ("盗", "刺", "猎", "狙", "斥候", "影")):
        spec, assist = "灵巧", "暗处掩护 / 弱点标记援护"
    else:
        spec, assist = "体魄", "侧翼夹击 / 替你挡刀援护"
    return {
        "name": str(npc.get("name") or "队友"),
        "role": role[:24],
        "hp": 18,
        "max_hp": 18,
        "specialty": spec,
        "assist_skill": assist,
        "attitude": int(npc.get("attitude") or 0),
        "micro_status": str(npc.get("micro_status") or "与你并肩而行"),
    }


# ---------------------------------------------------------------------------
# 5. Long-Range Chapter Auto-Summarizer (Prevents 50+ Turn Amnesia)
# ---------------------------------------------------------------------------

async def summarize_chapter(
    *,
    chapter_no: int,
    turns_slice: list[dict[str, Any]],
    world_name: str,
    provider: str | None = None,
) -> dict[str, Any]:
    """Condense a slice of turns into a crisp chapter title + summary for long-term memory."""
    if not turns_slice:
        return {"chapter_no": chapter_no, "title": f"第 {chapter_no} 章", "summary": ""}
    start_t = turns_slice[0]["turn_no"] + 1
    end_t = turns_slice[-1]["turn_no"] + 1
    digest = "\n".join(
        f"T{t['turn_no'] + 1} 行动:{str(t.get('player_input',''))[:60]} -> {str(t.get('narrative',''))[:160]}"
        for t in turns_slice
    )
    prompt = f"""请将以下「{world_name}」第 {start_t}–{end_t} 幕的剧情浓缩为一章连载小说卷宗摘要（用于长程记忆防失忆）：
{digest}

只输出合法 JSON：
{{"title":"4-10字章回标题","summary":"80-140字，保留关键人物、已解决冲突、获得的关键物品与未解伏笔"}}"""

    try:
        raw = await llm_client.complete(
            [{"role": "user", "content": prompt}],
            provider=provider,
            temperature=0.4,
            max_tokens=360,
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, dict) and parsed.get("summary"):
            return {
                "chapter_no": chapter_no,
                "turn_range": f"T{start_t}-T{end_t}",
                "title": str(parsed.get("title") or f"第 {chapter_no} 章")[:24],
                "summary": str(parsed["summary"]).strip()[:240],
            }
    except Exception:
        pass

    return {
        "chapter_no": chapter_no,
        "turn_range": f"T{start_t}-T{end_t}",
        "title": f"第 {chapter_no} 章·风云起",
        "summary": "；".join(str(t.get("narrative", ""))[:40] for t in turns_slice[-3:]),
    }
