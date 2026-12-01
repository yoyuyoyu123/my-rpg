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
    "webnovel": (
        "【文风：网文爽感 GM】\n"
        "- 每段 2–4 句短段呼吸感，动作特写与短台词交错，拒绝大段文字墙。\n"
        "- 重视侧面衬托：主角亮底牌、大成功或压场时，写出旁观者或对手的错愕、敬畏与小动作反应。\n"
        "- 回合末留一个具体可抓的眼前钩子（声响、物件异样、人物异动），不写空洞谜语。\n"
        "- 概念转译：若玩家动用脑洞/Meta技能，保留效果但转译为本世界观的自然描写，不出戏。"
    ),
    "theater": (
        "【文风：剧场对白流】\n"
        "- 1–2 句极短动作特写与简短台词交错推进，突出留白、反差张力与微表情。\n"
        "- 对话干脆鲜活，人物口癖鲜明。"
    ),
    "realistic": (
        "【文风：写实白描】\n"
        "- 克制、接地气的白描笔法，注重器物、环境与市井生活质感，不堆砌辞藻。"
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

    system_prompt = f"""你是中文互动小说与 AI 跑团的金牌写手。你只负责把「已裁定的本回合事件」写成极具沉浸感的第二人称（“你”）正文，严禁替玩家做决定或越权替玩家开口。

【世界观】{intent.get('world_name')}｜时间与天气：第{wt.get('day',1)}天 · {wt.get('period','黄昏')} · {wt.get('weather','阴云')}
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

【输出格式与详略节奏】
1. **反谜语人 & 反全员苦大仇深铁律**：所有人物说话必须**鲜活、说人话、有烟火气**！严禁把普通人写成苦大仇深的阴谋家，严禁动不动“脸色一沉 / 压低声音 / 意味深长 / 背后有大阴谋”的廉价套路！尊重当前题材氛围（轻松就写得鲜活带感，冒险就写得痛快淋漓）。
2. **详写略写**：赶路、琐碎过渡一句带过；把 80% 篇幅留给**眼前最有趣的人物交锋、爽快反转、新奇体验或明确收获**（{('开篇必须3秒明牌：直接用大白话+强画面感交代清「这个世界在干嘛、你是谁、你眼下必须解决什么具体目标与冲突」，绝不云里雾里！' if turn_no == 0 else '260–460字精炼鲜活，句句有戏')}）。
3. 正文结束后空一行，单独写一行 `选项：`，再给 3–4 条具体行动选项（`1 ...` `2 ...` `3 ...`），其中**至少 1 条联动玩家背包物品/技能，至少 1 条以 CRPG 检定标签开头（如 `[感知]` `[话术]` `[力量]` `[潜行]` `[智识]`）**，体现清晰的博弈选择。
4. 不要输出任何 JSON、系统状态栏或幕后说明。"""

    msgs: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for h in recent_history[-6:]:
        if h.get("player_input"):
            msgs.append({"role": "user", "content": h["player_input"]})
        if h.get("narrative"):
            msgs.append({"role": "assistant", "content": h["narrative"]})

    user_msg = (
        f"开局：我是{state.get('name')}（{state.get('identity')}），身处{state.get('location')}。开始第一章。（正文结束后务必空一行写“选项：”并提供3-4条编号行动选项）"
        if turn_no == 0
        else f"{player_input}\n\n（回复末尾务必空一行单独写“选项：”，给出3-4条编号行动选项，至少1条联动背包物品或技能）"
    )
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
