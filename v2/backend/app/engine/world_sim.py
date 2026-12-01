"""Layer 0: Living World Simulation Engine v2 — Offscreen NPC Lives, Overt/Covert Threads & Delayed Ripples.

Bidirectional World <-> Player Architecture:
1. Offscreen NPC Autonomy (`npc_lives`): NPCs have their own locations, goals & offscreen actions (respecting lock_level='full').
2. Overt & Covert Plot Threads (`plot_threads`): Tracks both 明线 (player-visible arcs) and 暗线 (behind-the-scenes schemes).
3. Delayed Consequence Queue (`pending_consequences`): Player choices plant timed ripples that detonate N turns later!
4. World -> Player Pushback (`world_economy.price_multiplier`, node danger shifts, weather shifts, epithet/fame).
"""
from __future__ import annotations

import json
import re
from typing import Any

from app.llm import llm_client
from app.world_engine.lexicon import resolve_world_lexicon
from app.world_engine.state_machines import apply_universal_world_mutations, ensure_universal_world_state


def _extract_json(raw: str) -> dict[str, Any] | None:
    text = str(raw or "").strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.I)
    if fenced:
        text = fenced.group(1).strip()
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None


async def tick_living_world(
    *,
    intent: dict[str, Any],
    state: dict[str, Any],
    npcs: list[dict[str, Any]] | None = None,
    turn_no: int,
    provider: str | None = None,
) -> dict[str, Any]:
    """Run one Living World Simulation pulse: offscreen NPC lives + overt/covert threads + delayed ripples."""
    world_name = intent.get("world_name") or "未知世界"
    wt = state.get("world_time") or {"day": 1, "period": "黄昏", "weather": "阴云"}
    nodes = [f"{n.get('name')}({n.get('danger','警戒')})" for n in (state.get("map_nodes") or [])[:8]]
    factions = state.get("factions") or []
    chron = (state.get("chronicle") or [])[-5:]
    done_q = [q.get("title") for q in (state.get("quests") or []) if q.get("status") == "done"]
    existing_events = state.get("world_events") or []
    existing_threads = state.get("plot_threads") or []
    npc_lives = state.get("npc_lives") or []
    unlocked_npcs = [
        f"{n.get('name')}({n.get('role','')},态度:{n.get('attitude',0)})"
        for n in (npcs or [])[:8]
        if n.get("lock_level") != "full"
    ]
    cur_epithet = state.get("world_epithet") or "无名旅者"

    prompt = f"""你是开放世界 RPG 的「活世界后台演化引擎」（World & NPC Autonomous Simulator）。
世界里的一切都在自然运转：NPC 有自己的日常、爱好、工作与小算盘；世界各地会发生新鲜事、比赛、奇遇或大事件；主角的作为会在街头巷尾引发真实反响。

【重要基调铁律——严禁全员苦大仇深与强行阴谋论！】
- **只有当世界/标签明确包含「悬疑/克苏鲁/权谋/暗黑/宫斗」时，才允许编造幕后黑手与阴谋暗线！**
- 对于奇幻冒险、异世界转生、轻松搞笑、温馨日常、热血升级类剧本：**严禁把普通路人/酒鬼/店员写成“某地下势力的棋子”或“苦大仇深的阴谋家”！**
- 活世界演化应该多写**新鲜有趣、能给玩家带来乐子和新目标的世态变化**：例如新奇的悬赏/委托、异兽/奇观出没、集市拍卖/庆典、搞笑的街头传闻、竞争对手的炫耀或出糗、NPC 各自的正常生活（忙着打铁/约会/抢S级委托/炫耀新装备）！

【世界观】{world_name}｜第{wt.get('day',1)}天·{wt.get('period','黄昏')}·{wt.get('weather','阴云')}
【主角现状】{state.get('name')}（世称：{cur_epithet}）｜位于：{state.get('location')}｜Lv.{state.get('level', 1)}
【核心标签】{'、'.join(intent.get('selected_tags') or []) or '无'}
【已知地图节点】{'、'.join(nodes) or '未知'}
【活跃 NPC（可幕后行动）】{'；'.join(unlocked_npcs) or '暂无'}
【NPC 此前幕后状态】{json.dumps(npc_lives[-5:], ensure_ascii=False)}
【各大势力】{json.dumps(factions, ensure_ascii=False)}
【主角近期重大事迹】{'；'.join(chron) or '刚崭露头角'}
【已完成任务】{'、'.join(done_q) or '无'}
【当前世界大事件】{json.dumps(existing_events, ensure_ascii=False)}
【当前明暗线路】{json.dumps(existing_threads[-6:], ensure_ascii=False)}

请推演本轮活世界脉冲（说人话、贴合当前题材基调、有趣生动、绝不谜语人）：
1. `news`：1 条生动有趣的街头快报或主角引发的蝴蝶效应传闻；
2. `world_event`：推进或新开 1 个贴合本世界基调的大事件/新鲜事（如讨伐潮、庆典、奇物现世、比赛等）；
3. `npc_moves`：推演 1–2 名非全锁 NPC 在幕后的正常生活/行程（不要个个都在搞阴谋！）；
4. `plot_thread`：推进或新开 1 条「明线」（仅当题材本身是悬疑/暗黑时才用「暗线」）；
5. `delayed_ripple`：可选，根据主角近期作为埋一个 **2–4 回合后自然兑现的后续回响**（可以是好消息、奇遇、搞笑报复或新委托，不必总是埋伏追杀！）；
6. `price_multiplier`：市场行情系数（`0.85`~`1.35`）；
7. 可选：`node_shift`、`weather`、`epithet`。

只输出合法 JSON：
{{"news":{{"headline":"8-18字生动快报","detail":"1-2句具体变化","caused_by_player":true}},"world_event":{{"title":"世界大事件名","stage":"当前阶段","progress_delta":1,"max_stage":5,"impact":"全局影响"}},"npc_moves":[{{"name":"NPC名","location":"所在地点","goal":"个人日常目标","offscreen_action":"此刻在忙什么(15-30字)"}}],"plot_thread":{{"kind":"明线","title":"线路标题","progress_delta":1,"max_progress":5,"next_beat":"下一步看点","secret_note":""}},"delayed_ripple":{{"cause":"主角之前的作为","effect":"几回合后自然兑现的有趣后果","delay_turns":3}},"impression_delta":{{"fame":0,"aura":0,"trust":0}},"attention_delta":{{"delta":0,"reason":""}},"calendar_add":{{"title":"","trigger_day":0,"location":"","desc":""}},"relations_add":[{{"a":"","b":"","kind":""}}],"ambient_update":{{"name":"","intensity":1,"trend":"","effect":""}},"price_multiplier":1.0,"node_shift":{{"name":"","danger":"安全/警戒/危险"}},"weather":"","epithet":""}}"""

    try:
        raw = await llm_client.complete(
            [{"role": "user", "content": prompt}],
            provider=provider,
            temperature=0.82,
            max_tokens=850,
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, dict) and parsed.get("news"):
            return parsed
    except Exception:
        pass

    has_deeds = bool(chron or done_q)
    return {
        "news": {
            "headline": f"关于{state.get('name', '旅者')}的趣闻在街头传开了" if has_deeds else f"{world_name}今日热闹非凡",
            "detail": f"{state.get('location', '当地')}来了几批新面孔，不少人在打听最新的委托与好物。",
            "caused_by_player": has_deeds,
        },
        "world_event": {
            "title": f"{world_name}·新风潮",
            "stage": "渐入佳境",
            "progress_delta": 1,
            "max_stage": 5,
            "impact": "各地往来增多，新的机会与委托不断冒出来。",
        },
        "npc_moves": [],
        "plot_thread": {
            "kind": "明线",
            "title": f"{world_name}的新动向",
            "progress_delta": 1,
            "max_progress": 5,
            "next_beat": "各地冒出了一批值得去凑热闹的新机遇",
            "secret_note": "",
        },
        "delayed_ripple": {},
        "price_multiplier": 1.0,
        "node_shift": {},
        "weather": "",
        "epithet": "",
    }


def pop_due_consequences(state: dict[str, Any], turn_no: int) -> list[dict[str, Any]]:
    """Pop any delayed player-caused consequences whose `trigger_turn <= turn_no`."""
    queue = state.get("pending_consequences") or []
    due: list[dict[str, Any]] = []
    for item in queue:
        if not item.get("triggered") and int(item.get("trigger_turn") or 99999) <= turn_no:
            item["triggered"] = True
            due.append(item)
    return due


def apply_world_pulse(
    state: dict[str, Any],
    pulse: dict[str, Any],
    turn_no: int,
    locked_npc_names: set[str] | None = None,
    intent: dict[str, Any] | None = None,
) -> list[str]:
    """Mutates `state` in-place with the World Pulse results and returns human-readable deltas."""
    ensure_universal_world_state(state)
    deltas: list[str] = []
    if not isinstance(pulse, dict):
        return deltas
    locked = locked_npc_names or set()
    lex = resolve_world_lexicon(intent)
    deltas.extend(apply_universal_world_mutations(state, pulse, lex))

    # 1. Rumor / World News Feed
    news = pulse.get("news")
    if isinstance(news, dict) and news.get("headline"):
        feed = state.setdefault("world_news", [])
        entry = {
            "id": f"wn_{len(feed) + 1}_{turn_no}",
            "turn_no": turn_no,
            "headline": str(news["headline"]).strip()[:40],
            "detail": str(news.get("detail") or "").strip()[:140],
            "caused_by_player": bool(news.get("caused_by_player", False)),
        }
        feed.append(entry)
        if len(feed) > 20:
            state["world_news"] = feed[-20:]
        tag = "🦋 蝴蝶效应" if entry["caused_by_player"] else "🌍 世界动态"
        deltas.append(f"{tag}：{entry['headline']}")

    # 2. Global World Events
    we = pulse.get("world_event")
    if isinstance(we, dict) and we.get("title"):
        wtitle = str(we["title"]).strip()[:30]
        events = state.setdefault("world_events", [])
        existing = next((e for e in events if e.get("title") == wtitle), None)
        if existing:
            existing["progress"] = min(
                int(existing.get("max_stage") or 5),
                int(existing.get("progress") or 1) + max(1, int(we.get("progress_delta") or 1)),
            )
            if we.get("stage"):
                existing["stage"] = str(we["stage"])[:24]
            if we.get("impact"):
                existing["impact"] = str(we["impact"])[:80]
        else:
            events.append({
                "title": wtitle,
                "stage": str(we.get("stage") or "初现端倪")[:24],
                "progress": max(1, int(we.get("progress_delta") or 1)),
                "max_stage": max(3, int(we.get("max_stage") or 5)),
                "impact": str(we.get("impact") or "")[:80],
            })
        if len(events) > 5:
            state["world_events"] = events[-5:]

    # 3. Offscreen NPC Autonomous Lives (respecting full-lock!)
    npc_lives = state.setdefault("npc_lives", [])
    for nm in (pulse.get("npc_moves") or []):
        if not isinstance(nm, dict) or not nm.get("name"):
            continue
        nname = str(nm["name"]).strip()[:28]
        if nname in locked:
            continue
        loc = str(nm.get("location") or state.get("location") or "")[:30]
        goal = str(nm.get("goal") or "")[:40]
        act = str(nm.get("offscreen_action") or "")[:70]
        existing_nl = next((x for x in npc_lives if x.get("name") == nname), None)
        if existing_nl:
            existing_nl.update({"location": loc, "goal": goal or existing_nl.get("goal", ""), "offscreen_action": act, "updated_turn": turn_no})
        else:
            npc_lives.append({"name": nname, "location": loc, "goal": goal, "offscreen_action": act, "updated_turn": turn_no})
        if act:
            deltas.append(f"👤 幕后动态：{nname}（{loc}）")

    # 4. Overt / Covert Plot Threads (明暗双线)
    pt = pulse.get("plot_thread")
    if isinstance(pt, dict) and pt.get("title"):
        ptitle = str(pt["title"]).strip()[:30]
        pkind = "暗线" if str(pt.get("kind")) == "暗线" else "明线"
        threads = state.setdefault("plot_threads", [])
        ex_t = next((t for t in threads if t.get("title") == ptitle), None)
        if ex_t:
            ex_t["progress"] = min(
                int(ex_t.get("max_progress") or 5),
                int(ex_t.get("progress") or 1) + max(1, int(pt.get("progress_delta") or 1)),
            )
            if pt.get("next_beat"):
                ex_t["next_beat"] = str(pt["next_beat"])[:60]
            if pt.get("secret_note"):
                ex_t["secret_note"] = str(pt["secret_note"])[:90]
        else:
            threads.append({
                "id": f"pt_{len(threads) + 1}_{turn_no}",
                "kind": pkind,
                "title": ptitle,
                "progress": max(1, int(pt.get("progress_delta") or 1)),
                "max_progress": max(3, int(pt.get("max_progress") or 5)),
                "next_beat": str(pt.get("next_beat") or "")[:60],
                "secret_note": str(pt.get("secret_note") or "")[:90],
            })
        if len(threads) > 8:
            state["plot_threads"] = threads[-8:]

    # 5. Delayed Consequence Queue (延时因果雷)
    dr = pulse.get("delayed_ripple")
    if isinstance(dr, dict) and dr.get("effect"):
        queue = state.setdefault("pending_consequences", [])
        delay = max(1, min(6, int(dr.get("delay_turns") or 3)))
        queue.append({
            "id": f"rip_{len(queue) + 1}_{turn_no}",
            "cause": str(dr.get("cause") or "此前的抉择")[:60],
            "effect": str(dr["effect"]).strip()[:100],
            "trigger_turn": turn_no + delay,
            "triggered": False,
        })
        if len(queue) > 15:
            state["pending_consequences"] = queue[-15:]

    # 6. World Economy Price Multiplier (World -> Player pushback!)
    pm = pulse.get("price_multiplier")
    if isinstance(pm, (int, float)) and 0.5 <= float(pm) <= 2.5:
        econ = state.setdefault("world_economy", {"price_multiplier": 1.0})
        new_pm = round(float(pm), 2)
        if abs(new_pm - float(econ.get("price_multiplier", 1.0))) >= 0.08:
            econ["price_multiplier"] = new_pm
            deltas.append(f"💹 市场物价波动：×{new_pm}")

    # 7. Map Node Danger Shift
    ns = pulse.get("node_shift")
    if isinstance(ns, dict) and ns.get("name") and ns.get("danger") in ("安全", "警戒", "危险"):
        for n in (state.get("map_nodes") or []):
            if n.get("name") == str(ns["name"]).strip() and n.get("danger") != ns["danger"]:
                n["danger"] = ns["danger"]
                deltas.append(f"🗺️ {n['name']} 局势变为「{ns['danger']}」")
                break

    # 8. Weather shift
    if pulse.get("weather") and str(pulse["weather"]).strip():
        wt = state.setdefault("world_time", {"day": 1, "period": "黄昏", "weather": "阴云"})
        new_w = str(pulse["weather"]).strip()[:12]
        if new_w != wt.get("weather"):
            wt["weather"] = new_w
            deltas.append(f"⛈️ 天气转变为：{new_w}")

    # 9. Protagonist World Epithet / Fame
    if pulse.get("epithet") and str(pulse["epithet"]).strip():
        ep = str(pulse["epithet"]).strip()[:20]
        if ep != state.get("world_epithet"):
            state["world_epithet"] = ep
            deltas.append(f"📣 世人新称号：「{ep}」")

    return deltas
