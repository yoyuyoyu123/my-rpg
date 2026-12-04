"""Layer 1: Session Zero — generates 3 concrete, research-backed opening anchor cards.

Solves "I don't know who I am, where I am, or what is happening" on Turn 1.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from app.engine.v1_assets import RATING_DIRECTIVES, TONE_DEFS, get_world_expansion, sample_orthogonal_recipe
from app.engine.webnovel_blueprints import get_blueprint, match_blueprint, opening_golden_chapters_hint
from app.llm import llm_client
from app.research_loader import get_world, sample_research_inspirations


def _extract_json(raw: str) -> Any:
    text = str(raw or "").strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.I)
    if fenced:
        text = fenced.group(1).strip()
    dec = json.JSONDecoder()
    for m in re.finditer(r"[\[{]", text):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
            return obj
        except json.JSONDecodeError:
            continue
    return None


def _fallback_cards(world_name: str, entry_mode: str, custom_brief: str) -> list[dict[str, Any]]:
    is_game = entry_mode == "game"
    is_trans = entry_mode in ("trans", "game")
    hook = (
        f"游戏停服倒计时归零的瞬间，你带着残存的系统提示坠入「{world_name}」的边境据点，眼前正有一桩迫在眉睫的麻烦。"
        if is_game
        else (
            f"一场突如其来的跨界异象把你抛入「{world_name}」，尚未站稳脚跟，眼前的局势已容不得你发呆。"
            if is_trans
            else f"在「{world_name}」的一处热闹落脚点，一桩与你切身利益相关的变故正摆在眼前。"
        )
    )
    return [
        {
            "id": "card_1",
            "title": "白板新人起步",
            "protagonist_name": "林昼",
            "identity": custom_brief[:40] if custom_brief else f"初来乍到的{world_name}新人",
            "location": f"{world_name}·新人广场",
            "opening_hook": hook,
            "starting_items": [
                {"id": "item_1", "name": "新手行囊", "category": "装备", "quantity": 1, "equipped": True, "description": "装满基础干粮与实用小物件的随身背包"},
                {"id": "item_2", "name": "新手木牌", "category": "凭证", "quantity": 1, "equipped": False, "description": "刚领到的新人登记凭证，可以去接第一份简单委托"},
            ],
            "currency_name": "金币",
            "currency_amount": 20,
            "talent": "悟性过人（初次尝试新技能或关键检定+10）",
            "skill": {"name": "基础身法", "category": "专长", "realm": "入门", "proficiency": 35, "coefficient": 2.0, "description": "灵活实用的起步基本功"},
            "npc": {"name": "阿晴", "role": "热心新人接待员", "speaking_style": "元气直爽、语速轻快", "micro_status": "笑着挥手招呼你过去"},
            "hidden_endings": ["从无名新人成长为一代传奇", "白手起家打拼出属于自己的名号", "结交挚友游历四方逍遥自在"],
            "research_basis": "经典白板新人从零成长结构",
        }
    ]


async def generate_anchor_cards(
    *,
    world_id: str,
    world_name: str = "",
    preset_id: str = "",
    protagonist_name: str = "",
    tone: str = "",
    selected_tags: list[str] | None = None,
    narrative_structure: dict[str, str] | None = None,
    world_builder: dict[str, str] | None = None,
    identity_map: dict[str, str] | None = None,
    opening_mode: str = "",
    custom_brief: str = "",
    entry_mode: str = "native",
    start_mode: str = "fresh",
    isekai_trope: str = "",
    blueprint_id: str = "",
    rating: str = "",
    pace: str = "medium",
    provider: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    world = get_world(world_id)
    display_name = world_name.strip() or (world["name"] if world else "自定义世界")
    tags = [str(t).strip() for t in (selected_tags or []) if str(t).strip()][:16]
    ns = {k: str(v).strip() for k, v in (narrative_structure or {}).items() if str(v).strip()}
    wb = {k: str(v).strip() for k, v in (world_builder or {}).items() if str(v).strip()}
    imap = {k: str(v).strip() for k, v in (identity_map or {}).items() if str(v).strip()}
    inspirations = sample_research_inspirations(world_id, count=3, custom_keywords=" ".join(tags + list(ns.values()) + list(wb.values())) + " " + custom_brief)

    preset_note = ""
    if world and preset_id:
        p = next((x for x in (world.get("presets") or []) if x.get("id") == preset_id), None)
        if p:
            preset_note = f"特色玩法预设：{p.get('name', '')}（{p.get('note', '')}）"

    ns_labels = {
        "skeleton": "主线方向", "story_engine": "故事发动机", "growth_mode": "成长与爽感",
        "conflict_source": "核心冲突来源", "relationship": "关系结构", "info_structure": "信息结构",
        "embodiment": "存在形态", "trans_mechanism": "穿越机制", "trans_trigger": "穿越触发",
        "ending_direction": "结局方向",
    }
    extra_constraints = []
    if preset_note:
        extra_constraints.append(preset_note)
    if wb:
        extra_constraints.append("世界构建维度：" + "｜".join(f"{k}={v}" for k, v in wb.items()))
    if opening_mode.strip():
        extra_constraints.append(f"开局切入方式：{opening_mode.strip()}")
    if protagonist_name.strip():
        extra_constraints.append(f"玩家指定主角姓名：{protagonist_name.strip()}（3张卡都必须使用此姓名）")
    if imap:
        extra_constraints.append("多命名空间身份映射（严禁互换）：" + "｜".join(f"{k}={v}" for k, v in imap.items()))
    if tone.strip():
        tdef = TONE_DEFS.get(tone.strip(), "")
        extra_constraints.append(f"指定基调：{tone.strip()}" + (f"（{tdef}）" if tdef else ""))
    if rating.strip() and rating.strip() in RATING_DIRECTIVES:
        extra_constraints.append(RATING_DIRECTIVES[rating.strip()])
    bp = get_blueprint(blueprint_id.strip()) if blueprint_id.strip() else None
    if bp:
        refs = "、".join(bp.get("references") or [])
        extra_constraints.append(f"指定网文结构蓝图：《{bp['name']}》（参考：{refs}）——{bp.get('summary', '')}")
    else:
        bp = match_blueprint({
            "world_id": world_id, "world_name": display_name, "tone": tone, "custom_brief": custom_brief,
            "selected_tags": tags, "narrative_structure": ns, "isekai_trope": isekai_trope, "entry_mode": entry_mode,
        })
    golden_block = opening_golden_chapters_hint(bp) if bp else ""
    if golden_block:
        extra_constraints.append(golden_block)
    recipe = sample_orthogonal_recipe(
        world_id=world_id,
        seed_text=f"{uuid.uuid4().hex[:8]}|{custom_brief}|{tone}",
        user_structure=ns,
        tone=tone,
    )
    if recipe:
        extra_constraints.append("1.0 九轴正交配方（每轴1签绝不打架）：" + "｜".join(f"{k}={v}" for k, v in recipe.items()))
    expansion = get_world_expansion(world_id, preset_id)
    if expansion:
        extra_constraints.append(expansion)
    if ns:
        extra_constraints.append("完整叙事结构：" + "｜".join(f"{ns_labels.get(k, k)}={v}" for k, v in ns.items()))
    if tags:
        extra_constraints.append(f"玩家钦点研究库核心标签（必须自然融入开局与身份）：{'、'.join(tags)}")
    if custom_brief.strip():
        extra_constraints.append(f"玩家自由设定备注：{custom_brief.strip()}")
    extra_block = "\n".join(extra_constraints)

    entry_desc = {
        "native": "本土土著（直接扎根世界，有明确生计与人际牵绊）",
        "trans": "异世界穿越/转生（开局自带清晰穿越触发或刚落地的强烈反差，绝不跳过穿越仪式感）",
        "game": "游戏化世界穿越（停服/登入卷入游戏化异世界，自带可感知的系统面板、等级/技能规则与经典异世界开局钩子）",
    }.get(entry_mode, "本土土著")

    world_info = ""
    if world:
        world_info = f"世界设定：{world['prompt']}\n必见风味：{world['flavor']}\n命名规矩：{world['naming']}"
    elif custom_brief:
        world_info = f"玩家自定义世界：{custom_brief}"

    insp_lines = "\n".join(
        f"- [{x['medium']}] 主角位置：{x['protagonist_role']}｜结构特点：{x['narrative_features']}｜标签：{','.join(x['tags'])}"
        for x in inspirations
    )

    extra_section = f"【玩家高级自定义约束——最高优先级】\n{extra_block}" if extra_block else ""
    start_mode_block = (
        "【起步方式：🌱 白板新号（从零成长）——最高优先级！】\n"
        "- 主角是**干干净净的 1 级新人/刚落地者/刚踏入社会的新手**！**严禁强塞狗血前史、旧账、血海深仇、通缉或背锅处境**，让玩家真正从零开始建立自己的人际网、装备与名声！\n"
        "- 身份要简单自然、一秒有代入感（如：刚来城里准备注册的新人冒险者 / 刚穿越落地的无名小卒 / 刚入门的外门新弟子 / 刚盘下小铺的创业小白）。\n"
        "- 开场遇到的第一位 NPC 必须是**阳光直爽、表里如一的正常引路人或同期伙伴**（如热情的公会前台、豪爽的铁匠大叔、一起报名的搞笑同期），身上**没有任何见不得人的秘密**！\n"
        "- 短期目标（clear_goal）要简单实在、看得见摸得着（如：先去完成新人登记领第一份委托、赚到第一桶金换件趁手装备、或者试试刚觉醒的天赋）。"
        if start_mode != "preset"
        else "【起步方式：🎭 预设身份（自带处境开局）】主角开局已有明确的行业身份、现成的人际关系与眼前的具体处境/挑战，直接切入戏肉。"
    )

    trope_block = {
        "underworld": (
            "【经典网文套路：⚖️ 地府轮回·带记忆投胎（莽荒纪式）——最高优先级！】\n"
            "- 主角先在现实世界经历意外/大限，魂入幽冥地府，由判官审前生功德、观殿中奇图顿悟灵光，并在孟婆汤/轮回道变故中保住前世记忆与悟性投胎降生到目标世界！\n"
            "- 给主角的天赋/技能应体现「前世灵魂底蕴 / 观想悟性 / 高起点资质」，不强塞莫名其妙的旧账仇敌。"
        ),
        "goddess": (
            "【经典日轻套路：🕊️ 面见神明·转生谈判（美好世界/愧疚女神式）——最高优先级！】\n"
            "- **3 张卡的开局地点（location）都必须是「纯白转生空间 / 星空神殿 / 神明接待处」等转生中转站**，绝不能跳过神明直接落地城镇！\n"
            "- **开场在场 NPC 必须是一位性格鲜明的转生神明/女神**（例如：毒舌爱吐槽的笨蛋女神、搞错灵魂疯狂道歉的司命神、爱看乐子的创世神），说话轻快鲜活！\n"
            "- **opening_hook** 必须交代你离世/穿越的搞笑或意外瞬间，并且神明正摊开 **3 个离谱又好玩的专属外挂/神装**（外加允许讨价还价或把女神一起拐走的潜台词），让玩家在第 1 回合亲自挑外挂后再降临异世界！\n"
            "- 给主角的初始天赋/技能写成「待神明赐福」或极有意思的专属潜质。"
        ),
        "summon": (
            "【经典日轻套路：👑 王宫召唤·测废逆袭（盾勇/退队流式）——最高优先级！】\n"
            "- **开局地点（location）必须是「王都大殿 · 召唤魔法阵」**！\n"
            "- **opening_hook** 必须写出被召唤到王宫、水晶球把你的隐藏逆天技能误判成“怪异/无用废职”、贵族/同伴投来轻视目光的瞬间——但只有你自己看得到技能隐藏的逆天说明！\n"
            "- 给主角的天赋和技能必须带有**表面看似普通、实则离谱逆天的隐藏词条**！"
        ),
        "world_voice": (
            "【经典日轻套路：⚡ 世界之声·独有技能觉醒（史莱姆/蜘蛛子式）——最高优先级！】\n"
            "- **opening_hook** 必须写出临终念头触发机械空灵的【世界之声】连续刷屏赐予独有技能，睁眼落地异世界荒野/新手地点的震撼与兴奋！\n"
            "- 给主角的天赋和技能必须像日轻【独有技能】一样离谱好玩（如《全能解析》《暴食吸收》《无限合成》等）。"
        ),
        "game_shutdown": (
            "【经典日轻套路：🎮 停服穿越·真身降临（骨王/记录的地平线式）——最高优先级！】\n"
            "- **opening_hook** 必须写出游戏停服倒计时归零没掉线、风声痛觉变真实、眼前浮现游戏面板、原本固定台词的NPC突然活生生开口的震撼瞬间！"
        ),
    }.get(isekai_trope, "")

    custom_override = (
        f"【🚨 玩家手写开局备注——绝对最高优先级，压过一切默认套路与地点模板！】\n"
        f"玩家亲口指定了：「{custom_brief.strip()}」\n"
        f"- 3 张卡的开局地点（location）、落地经过和开场画面**必须 100% 紧扣玩家这句话**，绝不擅自改成别的地点或套路！\n"
        f"- 若玩家备注适合一个人安静起步（如垃圾场醒来、荒野求生、独自摸索），**严禁强塞 NPC**，直接将 `npc` 设为 `null`！\n"
        if custom_brief.strip()
        else ""
    )

    needs_opening_npc = isekai_trope in ("goddess", "summon")
    npc_json_hint = (
        '"npc":{"name":"神明或NPC姓名","role":"身份","speaking_style":"说话口癖","micro_status":"2-6字动作神态"}'
        if needs_opening_npc
        else '"npc":null'
    )
    npc_rule_line = (
        "8. 有 **1 位开场就在场的具名 NPC**（如转生神明或王宫鉴定师，性格鲜活直爽）；"
        if needs_opening_npc
        else "8. **开场必须保持主角独自一人（`npc` 固定填 `null`）**：大多数好故事都是先让主角独自醒来、探索环境、摸索外挂/金手指，等探索一会儿后再自然遇到第一个 NPC！严禁开局就强塞一个 NPC 在旁边说教！"
    )

    prompt = f"""你是中文畅销网文与轻小说的 Session Zero 导演。
请为玩家生成 **3 张风格迥异、极有代入感与追更欲** 的开局卡！

{custom_override}【世界】{display_name}
{world_info}
{trope_block}
{start_mode_block}
{extra_section}
【入场方式】{entry_desc}
【篇幅】{pace}
【551部作品研究库抽样参考（只借鉴抽象开局结构，严禁照搬原作人名）】
{insp_lines or '无'}

每张卡片必须满足：
1. 有明确、符合本世界命名规矩的 **主角姓名 + 身份起步**（严禁留空或叫“无名旅人”）；
2. 有明确、有生活气息的 **具体开局地点**（若玩家写了备注，必须严格按备注设定地点）；
3. 有 **2 句大白话「世界现状明牌」（world_premise）**：用轻松直白的话交代这个世界怎么玩、有什么核心规则（如公会等级/修仙境界/赚钱门路），让玩家 3 秒看懂世界！
4. 有 **1 句带爽感期待的「起步目标」（clear_goal）**：**严禁写成给陌生老板当免费苦力/分拣杂物/扫地端盘子不然饿肚子这种憋屈打工任务！**如果玩家带有系统/抽卡/外挂，起步目标必须是立刻爽玩外挂（如完成首次抽卡出金、测试离谱神技、捡漏翻身赚大钱）；
5. 有 **1 个生动有画面感的开场一幕（opening_hook）**（写清具体怎么来到/醒在这个开局地点，像正统网文/轻小说第一章）；
6. 有 **2–3 件朴实有用的初始物品**和合理的起步资金；
7. 有 **1 条带明确触发条件与+10效果的天赋**（格式：`天赋名（触发条件与+10增益）`）和 **1 个起步技能**；
{npc_rule_line}
9. 有 **3 个长线成长愿景（hidden_endings）**（如成长为传奇、建立势力、逍遥游历等）。

只输出合法 JSON 对象：
{{"cards":[{{"id":"card_1","title":"4-8字吸睛标题","protagonist_name":"姓名","identity":"具体身份与当前处境","location":"具体地点名","world_premise":"1-2句大白话交代世界核心规则、主要势力与眼下局势","clear_goal":"1句带爽感期待的短期起步目标","opening_hook":"2-3句有画面感和落地细节的开场一幕","starting_items":[{{"id":"it_1","name":"物品名","category":"武器/工具/凭证/消耗品","quantity":1,"equipped":true,"description":"简短描述"}}],"currency_name":"银两/铜币/信用点/金币等","currency_amount":15,"talent":"天赋名（具体触发场景检定+10）","skill":{{"name":"技能名","category":"类别","realm":"入门","proficiency":35,"coefficient":2.0,"description":"简短效果"}},{npc_json_hint},"hidden_endings":["候选结局1","候选结局2","候选结局3"],"research_basis":"借鉴的结构一句话"}}]}}"""

    try:
        raw = await llm_client.complete(
            [{"role": "user", "content": prompt}],
            provider=provider,
            model=model,
            temperature=0.92,
            max_tokens=3200,
        )
        parsed = _extract_json(raw)
        cards = parsed.get("cards") if isinstance(parsed, dict) else None
        if isinstance(cards, list) and len(cards) >= 1:
            return {"world_name": display_name, "inspirations": inspirations, "recipe": recipe, "cards": cards[:3], "fallback": False}
        err_msg = "模型未返回完整 JSON，已使用兜底开局卡"
    except Exception as exc:
        err_msg = f"生成开局卡失败（{exc}），已使用兜底开局卡"

    return {"world_name": display_name, "inspirations": inspirations, "recipe": recipe, "cards": _fallback_cards(display_name, entry_mode, custom_brief), "fallback": True, "warning": err_msg}
