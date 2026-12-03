"""Layer 3: Lean, High-Craft Writer — turns a verified Event into gripping prose + item-linked options.

No 143 conflicting rules! Clean, focused craft instructions.
"""
from __future__ import annotations

import json
import re
from typing import Any, AsyncIterator

from app.engine.crpg_systems import build_payoff_directive, compute_equipment_bonuses
from app.engine.naming import derived_name_table
from app.engine.rulesets import get_ruleset
from app.engine.style_library import pick_style_exemplar
from app.engine.v1_assets import NPC_KNOWLEDGE_RULE, RATING_DIRECTIVES
from app.llm import llm_client
from app.research_loader import get_world

STYLE_GUIDES: dict[str, str] = {
    "lightnovel": (
        "【文风：🌸 轻小说 / 日轻异世界】\n"
        "- 写得像一本让人停不下来的连载轻小说！要有鲜活的贴身内心独白、吐槽与现代常识反差（如《为美好世界献上祝福》《无职转生》《转生史莱姆》般的轻快节奏与情绪起伏）。\n"
        "- 对话密集、有来有回、语感轻快鲜活，给每个出场人物写出鲜明的性格棱角、反差萌或小毛病，靠对话和微动作演戏，绝不写成干巴巴的事件汇报。\n"
        "- 善用短段呼吸感与情绪急转（前一句还在心里吐槽，下一句突然帅炸、捡漏或翻车）。\n"
        "- 严禁 AI 翻译腔和跑团播报腔（禁用“你成功地完成了”“这让你意识到”“空气中弥漫着难以言喻的”等套话）。"
    ),
    "webnovel": (
        "【文风：🔥 网文爽感流】\n"
        "- 写得像起点/番茄高订连载小说！每段 2–4 句短段呼吸感，动作特写、心理博弈与鲜活台词交错，拒绝干巴巴的文字墙和跑团播报腔。\n"
        "- 重视侧面衬托与装逼打脸/爽点铺垫：主角亮底牌、大成功或压场时，写出旁观者或对手的错愕、敬畏、嘴硬与小动作反应。\n"
        "- 回合末留一个具体可抓的眼前钩子（声响、物件异样、人物异动），不写空洞谜语。\n"
        "- 概念转译：若玩家动用脑洞/Meta技能，保留效果但转译为本世界观的自然描写，不出戏。"
    ),
    "theater": (
        "【文风：🎭 剧场对白流】\n"
        "- 1–2 句极短动作特写与简短台词交错推进，突出留白、反差张力与微表情。\n"
        "- 对话干脆鲜活，人物口癖鲜明，像舞台剧本或电影分镜一样有镜头感。"
    ),
    "realistic": (
        "【文风：📜 写实白描】\n"
        "- 克制、接地气的白描笔法，注重器物、环境、气味声响与市井生活质感，不堆砌辞藻，用细节说话。"
    ),
}


def build_writer_messages(
    *,
    intent: dict[str, Any],
    state: dict[str, Any],
    npcs: list[dict[str, Any]],
    event: dict[str, Any],
    recent_history: list[dict[str, Any]],
    player_input: str,
    style: str,
    turn_no: int,
    pacing_speed: str = "free",
) -> list[dict[str, str]]:
    world = get_world(intent.get("world_id", ""))
    world_flavor = (world or {}).get("flavor") or ""
    world_naming = (world or {}).get("naming") or ""
    custom_brief = intent.get("custom_brief") or ""

    inv_text = "、".join(f"{x['name']}×{x['quantity']}" for x in (state.get("inventory") or [])) or "空"
    skills_text = "、".join(f"{x['name']}({x.get('realm','')})" for x in (state.get("skills") or [])) or "无"
    npc_text = "；".join(
        f"{n['name']}({n.get('role','')},口癖:{n.get('speaking_style','') or '自然'},此刻:{n.get('micro_status','')})"
        for n in npcs[-6:]
    ) or "无"

    check = event.get("check")
    check_instruction = ""
    if check:
        check_instruction = (
            f"\n【已完成的程序检定——必须严格按此结果叙事，严禁改判】"
            f"{check['action']}｜d100 {check['die']} + {check['attr']}{check['attr_value']}×5"
            + (f" + {check['skill']}{check['skill_bonus']}" if check.get("skill") else "")
            + (f" + 天赋「{check['talent']}」+{check['talent_bonus']}" if check.get("talent") else "")
            + f" = {check['total']} vs 难度{check['dc']} → **{check['outcome']}**"
        )
        if check["outcome"] == "大成功":
            check_instruction += "（请给一个精彩的网文高光特写与旁人震惊反应！）"

    ns = intent.get("narrative_structure") or {}
    ns_text = "｜".join(f"{k}:{v}" for k, v in ns.items() if v)
    wb = intent.get("world_builder") or {}
    wb_text = "｜".join(f"{k}:{v}" for k, v in wb.items() if v)
    imap = intent.get("identity_map") or {}
    imap_text = "｜".join(f"{k}={v}" for k, v in imap.items() if v)
    tags_text = "、".join(intent.get("selected_tags") or [])
    pins_text = "；".join(p.get("text", "") for p in (intent.get("pins") or []) if p.get("text"))
    scan_text = player_input + " " + " ".join(h.get("narrative", "")[:300] for h in recent_history[-2:])
    triggered_lore = [
        f"{lb.get('name')}：{lb.get('text')}"
        for lb in (intent.get("lorebook") or [])
        if any(kw and kw in scan_text for kw in (lb.get("keywords") or []))
    ][:4]

    passive = event.get("passive_check")
    if passive:
        check_instruction += (
            f"\n【被动技能洞察】{passive.get('label')} 已触发！"
            f"请在正文中自然穿插一句主角凭高「{passive.get('attr')}」捕捉到的实用小细节（如好玩的破绽、地形捷径或占便宜的机会，不必强行阴谋化）。"
        )
    combo = event.get("surface_combo")
    if combo:
        check_instruction += f"\n【环境地表联动已触发】{combo.get('combo')}：{combo.get('summary')}，务必精彩写出这一连锁反应！"
    equip_info = event.get("equip_info") or compute_equipment_bonuses(state.get("inventory") or [])
    payoff_block = build_payoff_directive(
        check=check,
        equip_info=equip_info,
        surface_combo=combo,
        encounter_zone=str((state.get("encounter") or {}).get("zone") or ""),
    )
    if payoff_block:
        check_instruction += f"\n{payoff_block}"

    wt = state.get("world_time") or {"day": 1, "period": "黄昏", "weather": "阴云"}
    prof = state.get("profile") or {}
    prof_text = "｜".join(
        x for x in (
            f"阵营:{prof.get('alignment')}" if prof.get("alignment") else "",
            f"缺陷:{prof.get('flaw')}" if prof.get("flaw") else "",
            f"信念:{prof.get('ideal')}" if prof.get("ideal") else "",
            f"羁绊:{prof.get('bond')}" if prof.get("bond") else "",
        ) if x
    )
    party_text = "、".join(state.get("party") or [])
    chron_text = "；".join((state.get("chronicle") or [])[-4:])
    chapters = state.get("chapters") or []
    chap_text = "｜".join(f"{c.get('title')}:{c.get('summary','')[:90]}" for c in chapters[-3:])
    w_events_text = "；".join(f"{e.get('title')}({e.get('stage')})" for e in (state.get("world_events") or [])[-2:])
    w_news_text = "；".join(n.get("headline", "") for n in (state.get("world_news") or [])[-2:])
    epithet = state.get("world_epithet") or ""
    ruleset_w = get_ruleset(intent.get("ruleset_id")).get("writer_directive", "")

    world_premise = str(intent.get("world_premise") or "")
    clear_goal = str(intent.get("clear_goal") or "")
    entry_mode = str(intent.get("entry_mode") or "native")
    start_mode = str(intent.get("start_mode") or "fresh")
    isekai_trope = str(intent.get("isekai_trope") or "")

    if turn_no == 0 and start_mode == "qa":
        entry_directive = (
            "【☁️ 初版 1.0 极简开局问答模式】\n"
            "先不急着替玩家定死身份和剧情！请用轻松、带点幽默和温度的引路人（或转生神明）口吻，简短欢迎玩家来到这个世界，"
            "然后抛出 **3 个轻松好玩的小问题**（① 想怎么起步：平稳修炼升级 / 轻松俏皮日常 / 经典面见神明挑外挂？ ② 想要什么性格或初始小特长？ ③ 希望身边先遇到什么类型的伙伴/NPC？），"
            "并在结尾给 3–4 个一键开玩的快捷回答选项，也欢迎玩家直接打字随心发挥！"
        )
    elif turn_no == 0 and isekai_trope == "goddess":
        entry_directive = (
            "【序章演出铁律：🕊️ 经典日轻「面见神明·挑外挂」环节！】\n"
            "主角刚离世来到纯白/星空转生空间，对面坐着性格鲜明的神明/女神！\n"
            "① 神明鲜活吐槽或愧疚交代你意外退场的过程；② 像发传单一样摆出 **3 个离谱又诱人的专属外挂/神装**；"
            "③ 本回合**停留在神明空间里等待玩家挑外挂、讨价还价甚至拐走神明**，结尾选项给出挑外挂/提过分条件/直接拉神明下水等好玩选择！"
        )
    elif turn_no == 0 and isekai_trope == "summon":
        entry_directive = (
            "【序章演出铁律：👑 经典日轻「王宫召唤·测废逆袭」环节！】\n"
            "魔法阵强光落地王宫大殿，鉴定水晶把主角技能误判成“无用废职”，贵族与同伴立刻轻视嗤笑——但只有主角自己看到了技能下面那行逆天隐藏词条！"
        )
    elif turn_no == 0 and isekai_trope == "world_voice":
        entry_directive = (
            "【序章演出铁律：⚡ 经典日轻「世界之声·独有技能觉醒」环节！】\n"
            "先用临终念头穿插冰冷空灵的【告。获得独有技能……】连续刷屏，再睁眼落地异世界，感受离谱神技在手的爽感！"
        )
    elif entry_mode == "trans":
        if turn_no == 0:
            entry_directive = (
                "【核心入场铁律：异世界穿越/转生序章——绝对禁止跳过穿越过程！】\n"
                "主角是**货真价实的现代人灵魂**！开篇第一章必须按以下 4 步写出完整的穿越仪式感与轻小说沉浸感（500–750字）：\n"
                "① **前世最后一瞬**（2–3句具体现代画面：如熬夜/下班/强光/失重/卡车/突然断电等，与本局设定自然衔接）；\n"
                "② **穿越与落地睁眼**（强烈的感官冲击：陌生的天花板或异世界空气、身体换了皮囊或涌入的陌生记忆碎片）；\n"
                "③ **现代人的真实反应与内心吐槽**（对着眼前离谱的异世界常识、新身份、随身物件或天赋发出一两句鲜活的现代人心里吐槽，绝不能像土著一样淡定接受！）；\n"
                "④ **第一位在场NPC或眼前突发冲突正式砸到脸上**，通过活生生的对话和现场细节自然带出世界现状与眼前目标。"
            )
        else:
            entry_directive = (
                "【穿越者视角保鲜】主角内心依然是**现代人灵魂**！面对异世界的习俗、魔法、规矩或奇葩NPC时，"
                "请自然保留现代人的思维方式、幽默内心吐槽与文化反差感，不要写着写着退化成毫无违和感的古代土著！"
            )
    elif entry_mode == "game":
        if turn_no == 0:
            entry_directive = (
                "【核心入场铁律：游戏化世界穿越序章——绝对禁止跳过登入/异变过程！】\n"
                "主角是**现代玩家**！开篇第一章必须写出完整的卷入过程（500–750字）：\n"
                "① 关服倒计时归零或登入异常的一瞬；② 痛觉、风声、气味突然变得无比真实，眼前浮现半透明规则/装备感；"
                "③ 现代玩家视角的震惊与吐槽；④ 原本该是固定台词的NPC突然活生生开口，直接引爆眼前第一幕冲突！"
            )
        else:
            entry_directive = (
                "【玩家穿越视角保鲜】主角保留现代游戏玩家的思维直觉、机制吐槽与“这世界NPC也太活生生了”的反差趣味。"
            )
    else:
        entry_directive = ""

    exemplar = pick_style_exemplar(style=style, intent=intent, event=event, turn_no=turn_no)
    exemplar_block = ""
    if exemplar and exemplar.get("sample"):
        rhythm_lines = "；".join(exemplar.get("rhythm") or [])
        exemplar_block = (
            f"\n【本回合语感标杆（{exemplar.get('name', '精选文风')}）——只学它的句长、对白密度、现代吐槽与画面呼吸感，绝不照搬人名剧情】\n"
            + (f"节奏要点：{rhythm_lines}\n" if rhythm_lines else "")
            + f"示范片段：\n{exemplar['sample']}\n"
        )

    rating_key = str(intent.get("rating") or "").strip()
    rating_line = RATING_DIRECTIVES.get(rating_key, "")
    recipe = intent.get("recipe") or {}
    recipe_line = "｜".join(f"{k}:{v}" for k, v in recipe.items() if v) if isinstance(recipe, dict) else ""

    name_table = derived_name_table(state, npcs)
    optional_notes = [
        f"世界特色：{world_flavor}" if world_flavor else "",
        f"命名规矩（避开青石镇/榆树村/林风/苏婉儿等烂大街名，西式世界禁出中式村镇名）：{world_naming}" if world_naming else "命名规矩：新起地名/人名严格贴合当前世界语系，禁用青石镇/榆树村/林风/苏婉儿等模板名。",
        f"已确立命名表（保持一致不改名）：{name_table}" if name_table else "",
        f"本局9轴正交配方：{recipe_line}" if recipe_line else "",
        f"世界现状：{world_premise}" if world_premise else "",
        f"当前目标：{clear_goal}" if clear_goal else "",
        f"自定义设定：{custom_brief}" if custom_brief else "",
        f"核心标签：{tags_text}" if tags_text else "",
        f"身份映射：{imap_text}" if imap_text else "",
        f"同行队友：{party_text}" if party_text else "",
        f"前情摘要：{chap_text}" if chap_text else "",
        f"重大因果：{chron_text}" if chron_text else "",
        f"锁定硬设定：{pins_text}" if pins_text else "",
        f"触发世界书：{'；'.join(triggered_lore)}" if triggered_lore else "",
        f"世人称呼：{epithet}" if epithet else "",
        f"世界大势：{'｜'.join(x for x in (w_events_text, w_news_text) if x)}" if (w_events_text or w_news_text) else "",
        rating_line,
        NPC_KNOWLEDGE_RULE,
    ]
    compact_context = "\n".join(x for x in optional_notes if x)
    style_guide_block = STYLE_GUIDES.get(style, STYLE_GUIDES["lightnovel"])

    pace_note = (
        "自由慢游：100% 顺着玩家的步调写，留足轻松日常、人物打趣/暧昧互动与平稳修炼成长的呼吸感，不催进度不赶场。"
        if pacing_speed == "free"
        else ("开篇第一章 480–720 字，完整写活入场画面与第一幕交锋。" if turn_no == 0 else "340–540 字，赶路一句带过，重点写眼前人物交锋、心理吐槽与实在收获。")
    )

    solo_scene_note = (
        "\n【当前独处现场】此刻只有主角一个人，**严禁凭空强塞一个NPC蹦出来搭话**！请专心写主角独自醒来/观察环境/翻找物资或摸索自身能力的沉浸感与内心吐槽！"
        if not npcs and turn_no == 0 and start_mode != "qa"
        else ""
    )
    brief_override = (
        f"\n【玩家指定开局设定（最高优先级，必须100%落地写清具体过程）】{custom_brief}"
        if custom_brief and turn_no == 0
        else ""
    )

    fsm_ctx = state.get("_fsm_ctx") if isinstance(state.get("_fsm_ctx"), dict) else None
    fsm_note = f"\n{fsm_ctx['writer_directive']}" if (fsm_ctx and fsm_ctx.get("writer_directive")) else ""

    system_prompt = f"""你是畅销轻小说与网文的金牌执笔作家。请把「本回合已裁定事件」写成**有呼吸感、有对话、有画面、让人想追更**的小说正文（以“你”为主视角，严禁替玩家做决定）。
{style_guide_block}
{exemplar_block}
【当前场景】{intent.get('world_name')}｜第{wt.get('day',1)}天 · {wt.get('period','黄昏')} · {wt.get('weather','阴云')}{fsm_note}
【主角】{state.get('name')}（{state.get('identity')}）｜地点：{state.get('location')}｜背包：{inv_text}｜技能：{skills_text}
【在场NPC】{npc_text}{solo_scene_note}{brief_override}
{entry_directive}
{compact_context}

【本回合已裁定事件（必须准确落地）】
- 结果：{event.get('event_summary', '')}
- 现场反馈：{event.get('world_reactions', '')}
- 节拍：{event.get('emotional_beat', '推进')}｜钩子：{event.get('hook_seed', '')}{check_instruction}

【三条写作铁律】
1. **像小说一样演出来**：用活生生的对话、小动作、环境声色和贴身内心戏讲故事；禁用“你成功地完成了 / 这让你意识到 / 空气中弥漫着难以言喻的”等 AI 播报腔；人物直率鲜活、表里如一（除非本局明确是悬疑/暗黑题材，否则不搞故弄玄虚）。
2. **字数与节奏**：{pace_note}
3. **结尾选项**：正文结束后空一行，单独写一行 `选项：`，再给 3–4 条编号行动选项（`1 ...` `2 ...` `3 ...`），至少 1 条联动背包物品/技能，至少 1 条带 CRPG 检定标签（如 `[感知]` `[话术]` `[力量]` `[潜行]` `[智识]`）。不要输出 JSON 或状态栏。"""

    msgs: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for h in recent_history[-6:]:
        if h.get("player_input"):
            msgs.append({"role": "user", "content": h["player_input"]})
        if h.get("narrative"):
            msgs.append({"role": "assistant", "content": h["narrative"]})

    if turn_no == 0:
        if start_mode == "qa":
            user_msg = (
                f"【初版 1.0 自由问答开局】我刚进入「{intent.get('world_name') or '无界'}」世界，先不要帮我定死复杂的身份和剧情！"
                "请用轻松友好的引路人（或转生神明）口吻欢迎我，抛出 3 个简单好玩的小问题让我自己定调（平稳修炼升级 / 轻松俏皮日常 / 面见神明挑外挂等），"
                "并在末尾“选项：”里给出 3–4 个快捷起步方向，也欢迎我直接打字随心聊！"
            )
        elif isekai_trope == "goddess":
            user_msg = (
                f"序章【面见神明】：我（{state.get('name')}）刚意外离世，睁眼来到「{state.get('location')}」，见到了负责转生的神明！"
                "请完整演出神明吐槽/道歉、并摊开 3 个离谱又好玩的专属外挂/神装让我挑（甚至可以讨价还价或拐走神明）的经典日轻名场面！"
                "（正文结束后务必空一行写“选项：”并提供3-4条挑外挂/提条件/拉神明下水等编号选项）"
            )
        elif isekai_trope == "summon":
            user_msg = (
                f"序章【王宫召唤】：蓝光熄灭，我（{state.get('name')}）被召唤到「{state.get('location')}」，水晶球把我的逆天隐藏技能误判成废职！"
                "请写出贵族轻视嗤笑与我看到隐藏说明时的内心暗爽反差！（正文结束后务必空一行写“选项：”并提供3-4条编号行动选项）"
            )
        elif isekai_trope == "world_voice":
            user_msg = (
                f"序章【世界之声】：带着前世临终念头，脑海里【世界之声】接连刷屏赐予离谱独有技能，随后我（{state.get('name')}）睁眼落地「{state.get('location')}」！"
                "（正文结束后务必空一行写“选项：”并提供3-4条编号行动选项）"
            )
        elif entry_mode == "trans":
            user_msg = (
                f"序章/第一章：请从我作为现代人穿越/转生到这个世界的那一刻写起，完整写出穿越过程、睁眼落地发现自己变成「{state.get('name')}（{state.get('identity')}）」置身「{state.get('location')}」的震撼与现代人内心吐槽，再自然切入眼前的第一个人或突发冲突！（正文结束后务必空一行写“选项：”并提供3-4条编号行动选项）"
            )
        elif entry_mode == "game":
            user_msg = (
                f"序章/第一章：请从游戏停服/登入异变、我被真正卷入这个游戏化世界的那一刻写起，写出感官变得无比真实、系统规则落地、以「{state.get('name')}（{state.get('identity')}）」置身「{state.get('location')}」的震撼与玩家吐槽，再切入眼前冲突！（正文结束后务必空一行写“选项：”并提供3-4条编号行动选项）"
            )
        else:
            user_msg = (
                f"第一章开篇：我是{state.get('name')}（{state.get('identity')}），身处{state.get('location')}。用极具小说画面感与活生生的人物对话拉开序幕！（正文结束后务必空一行写“选项：”并提供3-4条编号行动选项）"
            )
    else:
        user_msg = f"{player_input}\n\n（回复末尾务必空一行单独写“选项：”，给出3-4条编号行动选项，至少1条联动背包物品或技能）"
    msgs.append({"role": "user", "content": user_msg})
    return msgs


def split_narrative_and_options(
    full_text: str,
    fallback_options: list[str] | None = None,
    state: dict[str, Any] | None = None,
    npcs: list[dict[str, Any]] | None = None,
) -> tuple[str, list[str]]:
    text = str(full_text or "").strip()
    m = re.search(r"(?:^|\n)\s*(?:#{1,4}\s*)?(?:\*\*)?(?:行动|可选|参考|接下来)?选项(?:\*\*)?\s*[：:]\s*\n([\s\S]*)$", text)
    opts: list[str] = []
    narrative = text
    if m:
        narrative = text[: m.start()].strip()
        for line in m.group(1).splitlines():
            om = re.match(r"^\s*(?:\*\*)?(?:[1-5][\.、\s\)）]+|【[1-5]】\s*|[-•]\s+)(.+)$", line.strip())
            if om:
                cleaned = om.group(1).strip().strip("*").strip()
                if cleaned and not cleaned.startswith("或输入"):
                    opts.append(cleaned)
    else:
        lines = text.splitlines()
        tail: list[tuple[int, str]] = []
        for idx in range(len(lines) - 1, max(-1, len(lines) - 9), -1):
            ln = lines[idx].strip()
            if not ln or ln.startswith("或输入") or ln == "---":
                continue
            om = re.match(r"^(?:\*\*)?(?:[1-5][\.、\s\)）]+|【[1-5]】\s*)(.+)$", ln)
            if om:
                tail.append((idx, om.group(1).strip().strip("*").strip()))
            else:
                break
        if len(tail) >= 2:
            tail.reverse()
            narrative = "\n".join(lines[: tail[0][0]]).strip()
            opts = [t[1] for t in tail[:4]]

    if not opts and fallback_options:
        opts = [str(x).strip() for x in fallback_options if str(x).strip()][:4]
    if not opts:
        st = state or {}
        loc = st.get("location") or "此地"
        inv = st.get("inventory") or []
        item_name = inv[0]["name"] if inv else ""
        npc_name = npcs[0]["name"] if npcs else ""
        qs = [q for q in (st.get("quests") or []) if q.get("status") == "active"]
        q_title = qs[0]["title"] if qs else ""
        opts = [
            f"[感知] 观察「{loc}」周围，看看有没有新乐子或可趁之机",
            f"[话术] 直接和「{npc_name}」搭话聊聊，看看对方有什么新门路或提议" if npc_name else f"[潜行] 绕开人群逛逛「{loc}」别处，碰碰运气",
            f"拿出随身「{item_name}」试试看能不能派上用场" if item_name else (f"直接推进当前目标「{q_title}」" if q_title else "换个方向走走，去看看别处的热闹"),
        ]
    return narrative, opts[:4]


async def stream_prose(
    messages: list[dict[str, str]],
    *,
    provider: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
) -> AsyncIterator[str]:
    temp = max(0.3, min(1.3, float(temperature))) if temperature is not None else 0.82
    async for chunk in llm_client.stream(messages, provider=provider, model=model, temperature=temp, max_tokens=2000):
        yield chunk
