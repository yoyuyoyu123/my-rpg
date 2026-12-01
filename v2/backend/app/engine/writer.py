"""Layer 3: Lean, High-Craft Writer — turns a verified Event into gripping prose + item-linked options.

No 143 conflicting rules! Clean, focused craft instructions.
"""
from __future__ import annotations

import json
import re
from typing import Any, AsyncIterator

from app.engine.crpg_systems import build_payoff_directive, compute_equipment_bonuses
from app.engine.rulesets import get_ruleset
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

    if entry_mode == "trans":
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

    system_prompt = f"""你是中文畅销连载小说与轻小说的金牌执笔作家（同时服务于互动剧情引擎）。你只负责把「已裁定的本回合事件」写成**真正有小说阅读快感**的正文（以“你”为主视角，但必须有贴身镜头感、心理活动与文学画面，严禁替玩家做决定或越权替玩家开口）。

【世界观】{intent.get('world_name')}｜时间与天气：第{wt.get('day',1)}天 · {wt.get('period','黄昏')} · {wt.get('weather','阴云')}
{entry_directive}
{('【世界现状明牌】' + world_premise) if world_premise else ''}
{('【主角当前核心目标】' + clear_goal) if clear_goal else ''}
{('【世界大势与最新传闻】' + '｜'.join(x for x in (w_events_text, w_news_text) if x)) if (w_events_text or w_news_text) else ''}
{('【世人对主角的称呼/名声】' + epithet) if epithet else ''}
{('【世界特色】' + world_flavor) if world_flavor else ''}
{('【命名规矩】' + world_naming) if world_naming else ''}
{('【世界构建维度】' + wb_text) if wb_text else ''}
{('【自定义设定】' + custom_brief) if custom_brief else ''}
{('【本局叙事结构】' + ns_text) if ns_text else ''}
{('【核心标签】' + tags_text) if tags_text else ''}
{('【身份映射（严禁互换）】' + imap_text) if imap_text else ''}
{('【角色人格档案】' + prof_text) if prof_text else ''}
{('【同行小队队友（务必体现其在场互动）】' + party_text) if party_text else ''}
{('【前情章节摘要】' + chap_text) if chap_text else ''}
{('【重大因果与线索】' + chron_text) if chron_text else ''}
{('【玩家锁定硬设定（必须永久遵守）】' + pins_text) if pins_text else ''}
{('【触发的世界书条目】' + '；'.join(triggered_lore)) if triggered_lore else ''}
{ruleset_w}
【主角锚定】姓名：{state.get('name')}｜身份：{state.get('identity')}｜当前位置：{state.get('location')}
【随身背包】{inv_text}
【已掌握技能】{skills_text}
【在场/相关NPC】{npc_text}

{STYLE_GUIDES.get(style, STYLE_GUIDES['webnovel'])}

【本回合必须落地的已裁定事件】
- 客观结果：{event.get('event_summary', '')}
- 世界与NPC反馈：{event.get('world_reactions', '')}
- 情绪节拍：{event.get('emotional_beat', '推进')}
- 结尾钩子提示：{event.get('hook_seed', '')}{check_instruction}

【小说感与详略节奏铁律】
1. **彻底根除 AI 跑团播报腔**：严禁把正文写成“任务汇报/事件总结”！禁止出现「你成功地完成了……」「这让你意识到……」「空气中弥漫着一种难以言喻的……」「一股莫名的……」「似乎隐藏着什么」等廉价 AI 套话！要**演出来（Show, Don't Tell）**——用活生生的对话、环境声色、人物微动作和主角贴身内心戏让读者像在追更小说！
2. **正统网文与轻小说的人物烟火气**：人物气质要像畅销网文或轻松日轻里的活人——热心肠、直性子、爱吹牛、实在爱财、讲义气、嘴硬心软，大家各忙各的活、各赚各的钱，有话直说、表里如一！（只有当本局标签明确包含「悬疑/克苏鲁/权谋/暗黑」时，才写悬疑感；其余题材严禁故弄玄虚或强行制造神秘感！）
3. **详写略写与字数呼吸感**：赶路、琐碎过渡一句带过；把 80% 篇幅留给**眼前最有趣的人物交锋、内心反差吐槽、爽快反转或新奇体验**（{('开篇第一章 500–750 字：把穿越/落地画面、人物对话与核心冲突写饱满，同时自然交代清世界现状与眼前目标，绝不写成干巴巴的设定说明书！' if turn_no == 0 else '360–560 字，像连载小说的一节一样有画面、有对话、有心理戏、句句有戏')}）。
4. 正文结束后空一行，单独写一行 `选项：`，再给 3–4 条具体行动选项（`1 ...` `2 ...` `3 ...`），其中**至少 1 条联动玩家背包物品/技能，至少 1 条以 CRPG 检定标签开头（如 `[感知]` `[话术]` `[力量]` `[潜行]` `[智识]`）**，体现清晰的博弈选择。
5. 不要输出任何 JSON、系统状态栏或幕后说明。"""

    msgs: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for h in recent_history[-6:]:
        if h.get("player_input"):
            msgs.append({"role": "user", "content": h["player_input"]})
        if h.get("narrative"):
            msgs.append({"role": "assistant", "content": h["narrative"]})

    if turn_no == 0:
        if entry_mode == "trans":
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
