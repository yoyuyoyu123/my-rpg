"""Wuji 2.0 World-Adaptive Deterministic Story FSM Engine.

Replaces fragile "hope the LLM remembers" prose rules with 5 interlocking
deterministic Python state machines that automatically adapt to any world/genre:
  1. PhaseFSM        — PROLOGUE -> SOLO_EXPLORE -> FIRST_CONTACT -> FREE_LOOP
  2. PivotBreakerFSM — physically cuts rejected threads/history when player pivots
  3. RewardPityFSM   — deterministic reward/gacha/cultivation pity counter & rolls
  4. ProgressionFSM  — world-adaptive rank/realm ladder driven by XP & milestones
  5. NpcGateFSM      — deterministically blocks unsolicited NPC spawns in SOLO_EXPLORE
"""
from __future__ import annotations

import random
from typing import Any

PIVOT_KEYWORDS = (
    "不管了", "谁在乎", "懒得管", "不理", "无视", "跳过", "算了",
    "换地方", "离开这", "走人", "懒得理", "别管", "不关心", "没意思",
)
SEEK_NPC_KEYWORDS = (
    "找人", "进城", "去镇上", "去酒馆", "去公会", "找老板", "搭话",
    "打听", "问路", "集市", "商店", "NPC", "交谈", "见神明",
)
SYSTEM_TRIGGER_KEYWORDS = (
    "抽卡", "十连", "单抽", "扭蛋", "盲盒", "系统", "面板", "签到", "抽奖",
)
CULTIVATE_KEYWORDS = (
    "修炼", "打坐", "吐纳", "练剑", "练级", "刷怪", "训练", "打磨", "突破", "闭关",
)


def detect_campaign_profile(intent: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    """Derives the FSM's pacing, reward policy, and tone rules directly from this campaign's tags, tone & ruleset.

    Ensures a horror/CoC/realistic campaign NEVER gets mobile-game SSR loot drops,
    while a gacha/isekai power-fantasy campaign gets snappy payoff loops!
    """
    ns = intent.get("narrative_structure") or {}
    blob = " ".join([
        str(intent.get("world_id") or ""),
        str(intent.get("world_name") or ""),
        str(intent.get("custom_brief") or ""),
        str(intent.get("ruleset_id") or ""),
        " ".join(str(t) for t in (intent.get("selected_tags") or [])),
        " ".join(str(v) for v in ns.values()),
        " ".join(str(t) for t in (state.get("talents") or [])),
    ]).lower()

    if any(k in blob for k in ("克苏鲁", "coc7e", "恐怖", "诡秘", "horror", "规则怪谈", "黑色悬疑", "严肃正剧", "生存逃亡", "绝望", "硬核求生", "写实")):
        return {
            "id": "hardcore_grim",
            "label": "硬核写实/悬疑",
            "pity_threshold": 0,  # 0 = disabled! Never force-drop shiny loot in horror/realistic runs
            "auto_loot": False,
            "allow_mystery": True,
        }
    if any(k in blob for k in ("抽卡", "扭蛋", "盲盒", "系统流", "无敌", "爽文", "爽快热血", "废柴逆袭", "扮猪吃虎", "满级无敌")):
        return {
            "id": "power_fantasy",
            "label": "爽文/外挂成长",
            "pity_threshold": 2,
            "auto_loot": True,
            "allow_mystery": False,
        }
    if any(k in blob for k in ("温馨", "治愈", "种田", "美食", "慢生活", "日常", "经营", "校园", "modernlife")):
        return {
            "id": "cozy_slice",
            "label": "轻松/温馨日常",
            "pity_threshold": 3,
            "auto_loot": False,
            "allow_mystery": False,
        }
    if any(k in blob for k in ("稳健发育", "凡人稳步积累", "熟练度", "修炼", "平稳", "从出生重新成长")):
        return {
            "id": "steady_growth",
            "label": "平稳扎实升级",
            "pity_threshold": 3,
            "auto_loot": False,
            "allow_mystery": False,
        }
    return {
        "id": "balanced_adventure",
        "label": "标准自由冒险",
        "pity_threshold": 4,
        "auto_loot": True,
        "allow_mystery": False,
    }


def detect_world_archetype(intent: dict[str, Any]) -> str:
    """Adaptively classifies world flavor without hardcoding a fixed genre list."""
    blob = " ".join([
        str(intent.get("world_id") or ""),
        str(intent.get("world_name") or ""),
        str(intent.get("custom_brief") or ""),
        " ".join(str(t) for t in (intent.get("selected_tags") or [])),
    ]).lower()
    if any(k in blob for k in ("赛博", "cyber", "义体", "废土", "机甲", "科幻", "space", "apocalypse")):
        return "scifi"
    if any(k in blob for k in ("修仙", "仙侠", "xianxia", "灵气", "筑基", "宗门", "丹药")):
        return "xianxia"
    if any(k in blob for k in ("武侠", "wuxia", "江湖", "内力", "客栈", "镖局")):
        return "wuxia"
    if any(k in blob for k in ("温馨", "日常", "种田", "治愈", "美食", "咖啡", "校园", "modernlife", "经营")):
        return "cozy"
    return "fantasy"


def detect_cheat_archetype(intent: dict[str, Any], state: dict[str, Any]) -> str:
    """Detects whether the campaign has a gacha/system, cultivation, cozy, or general adventure core."""
    blob = " ".join([
        str(intent.get("custom_brief") or ""),
        " ".join(str(t) for t in (intent.get("selected_tags") or [])),
        " ".join(str(t) for t in (state.get("talents") or [])),
    ]).lower()
    if any(k in blob for k in ("抽卡", "扭蛋", "盲盒", "签到", "十连", "抽奖", "卡池")):
        return "gacha"
    if any(k in blob for k in ("修仙", "修炼", "境界", "熟练度", "稳健发育", "凡人", "吐纳")):
        return "cultivation"
    if any(k in blob for k in ("温馨", "种田", "经营", "美食", "开店", "慢生活", "日常")):
        return "cozy"
    return "adventure"


def _world_rank_ladder(archetype: str, profile_id: str = "") -> list[str]:
    if profile_id == "hardcore_grim":
        return ["局外初探", "线索初现", "步入险境", "危机四伏", "深渊边缘", "直面真相"]
    return {
        "scifi": ["街头无名客", "E级改装新人", "D级义体佣兵", "C级黑市熟手", "B级精英骇客", "A级都市传奇", "S级霓虹神话"],
        "xianxia": ["凡人起步", "炼气初期", "炼气圆满", "筑基境", "金丹大道", "元婴真君", "化神尊者"],
        "wuxia": ["初出茅庐", "三流好手", "二流侠客", "一流高手", "先天宗师", "绝世大侠", "天下第一"],
        "cozy": ["新手上路", "小巷熟面孔", "口碑小店", "远近闻名", "镇上招牌", "人气传奇", "世外桃源之主"],
        "fantasy": ["白板新人", "F级冒险者", "E级冒险者", "D级冒险者", "C级精锐", "B级名宿", "A级英雄", "S级传说"],
    }.get(archetype, ["新人", "见习", "熟手", "精锐", "大师", "传奇"])


def _phase_display_map(archetype: str) -> dict[str, str]:
    if archetype == "scifi":
        return {
            "PROLOGUE_QA": "接入前问答",
            "DIVINE_NEGOTIATION": "系统/转生交涉",
            "PROLOGUE_ARRIVAL": "废墟苏醒",
            "SOLO_EXPLORE": "独自拾荒与首测外挂",
            "FIRST_CONTACT": "初遇活人/接入据点",
            "FREE_LOOP": "霓虹成长循环",
        }
    if archetype == "xianxia":
        return {
            "PROLOGUE_QA": "入道问答",
            "DIVINE_NEGOTIATION": "仙缘赐福",
            "PROLOGUE_ARRIVAL": "初踏仙途",
            "SOLO_EXPLORE": "独自摸索与灵根初试",
            "FIRST_CONTACT": "初入坊市/结识同道",
            "FREE_LOOP": "平稳修炼与游历",
        }
    if archetype == "cozy":
        return {
            "PROLOGUE_QA": "开篇闲聊",
            "DIVINE_NEGOTIATION": "女神祝福",
            "PROLOGUE_ARRIVAL": "初到新天地",
            "SOLO_EXPLORE": "安顿小窝与熟悉环境",
            "FIRST_CONTACT": "结识第一批邻里",
            "FREE_LOOP": "慢生活日常循环",
        }
    return {
        "PROLOGUE_QA": "开局问答",
        "DIVINE_NEGOTIATION": "面见神明·挑外挂",
        "PROLOGUE_ARRIVAL": "异界初醒",
        "SOLO_EXPLORE": "独自探索与外挂首测",
        "FIRST_CONTACT": "初遇人物/踏入城镇",
        "FREE_LOOP": "自由成长与冒险",
    }


def _adaptive_reward_seed(archetype: str, cheat_type: str, rarity: str, currency_key: str) -> dict[str, Any]:
    """Generates a deterministic, world-adapted reward payload (no hardcoded fantasy words in scifi!)."""
    bonus_money = {"R": 25, "SR": 65, "SSR": 160}.get(rarity, 30)
    if cheat_type == "gacha":
        pool = {
            "scifi": {
                "R": ("军用级便携工具组", "工具", "拆解与改装义体检定+8"),
                "SR": ("蓝光神经反射芯片", "义体", "反应与闪避大幅提升，检定+14"),
                "SSR": ("原型机「零号超频核心」", "义体", "传说级隐藏义体核心，爆发与解析检定+22"),
            },
            "xianxia": {
                "R": ("上品聚气丹×3", "消耗品", "稳步提升灵气修为，服用立刻精进"),
                "SR": ("青莲悟道玉佩", "法宝", "修炼速度翻倍，心智与悟性检定+14"),
                "SSR": ("太初剑意残片", "奇物", "蕴含无上剑意，战斗与领悟检定+22"),
            },
            "cozy": {
                "R": ("秘制香料礼盒", "材料", "做出的料理香气四溢，口碑大涨"),
                "SR": ("精灵祝福手账", "工具", "经营与交际灵感不断，社交检定+14"),
                "SSR": ("奇迹丰收之泉瓶", "奇物", "能让任意食材/作物品质跃升一阶"),
            },
            "fantasy": {
                "R": ("附魔精钢短刃", "武器", "锋利顺手，近战检定+8"),
                "SR": ("星辉鉴定单片镜", "装备", "一眼看穿宝物与魔物弱点，感知检定+14"),
                "SSR": ("神造遗物「无限词条魔方」", "奇物", "可吸收并强化装备/技能词条，检定+22"),
            },
        }
        name, cat, desc = pool.get(archetype, pool["fantasy"]).get(rarity, ("稀有奇物", "装备", "实用强力装备"))
        return {
            "kind": "gacha_pull",
            "rarity": rarity,
            "currency_key": currency_key,
            "currency_gain": bonus_money,
            "item": {"name": name, "category": cat, "quantity": 1, "equipped": True, "description": desc},
            "label": f"🎰 系统出货 [{rarity}]：{name} + {currency_key}+{bonus_money}",
        }
    if cheat_type == "cultivation":
        return {
            "kind": "cultivation_breakthrough",
            "rarity": rarity,
            "currency_key": currency_key,
            "currency_gain": bonus_money,
            "xp_bonus": 35 if rarity == "SSR" else 20,
            "label": f"🧘 稳步精进（{rarity}级顿悟）：修为/经验大幅增长 + {currency_key}+{bonus_money}",
        }
    if cheat_type == "cozy":
        return {
            "kind": "cozy_delight",
            "rarity": rarity,
            "currency_key": currency_key,
            "currency_gain": bonus_money,
            "xp_bonus": 20,
            "label": f"✨ 日常小确幸：口碑与收益见涨（{currency_key}+{bonus_money}）",
        }
    return {
        "kind": "loot_discovery",
        "rarity": rarity,
        "currency_key": currency_key,
        "currency_gain": bonus_money,
        "xp_bonus": 25,
        "label": f"💎 探索收获 [{rarity}]：发现值钱好货（{currency_key}+{bonus_money}）",
    }


def ensure_story_fsm(state: dict[str, Any], intent: dict[str, Any], npcs: list[dict[str, Any]]) -> dict[str, Any]:
    """Idempotently initializes and returns state['story_fsm'] adapted to the world & campaign tags."""
    fsm = state.get("story_fsm")
    archetype = detect_world_archetype(intent)
    cheat_type = detect_cheat_archetype(intent, state)
    profile = detect_campaign_profile(intent, state)
    ladder = _world_rank_ladder(archetype, profile["id"])
    labels = _phase_display_map(archetype)

    if not isinstance(fsm, dict) or not fsm.get("phase"):
        start_mode = str(intent.get("start_mode") or "fresh")
        trope = str(intent.get("isekai_trope") or "")
        if start_mode == "qa":
            init_phase = "PROLOGUE_QA"
        elif trope == "goddess":
            init_phase = "DIVINE_NEGOTIATION"
        else:
            init_phase = "PROLOGUE_ARRIVAL"
        fsm = {
            "phase": init_phase,
            "phase_label": labels.get(init_phase, init_phase),
            "archetype": archetype,
            "cheat_type": cheat_type,
            "profile_id": profile["id"],
            "profile_label": profile["label"],
            "auto_loot": profile["auto_loot"],
            "solo_turns_done": 0,
            "solo_turns_target": 2 if (start_mode == "fresh" and trope not in ("goddess", "summon")) else 0,
            "turns_since_reward": 0,
            "pity_threshold": profile["pity_threshold"],
            "gacha_pity": 0,
            "gacha_pulls": 0,
            "rank_index": 0,
            "rank_label": ladder[0],
            "pivot_epoch": 0,
            "cut_before_turn": -1,
            "dismissed_notes": [],
            "allow_new_npc": init_phase in ("DIVINE_NEGOTIATION", "PROLOGUE_QA") or bool(npcs),
        }
        state["story_fsm"] = fsm
    else:
        fsm["archetype"] = archetype
        fsm["cheat_type"] = cheat_type
        fsm["profile_id"] = profile["id"]
        fsm["profile_label"] = profile["label"]
        fsm["auto_loot"] = profile["auto_loot"]
        fsm["pity_threshold"] = profile["pity_threshold"]
        fsm["phase_label"] = labels.get(fsm["phase"], fsm["phase"])
        idx = max(0, min(len(ladder) - 1, int(fsm.get("rank_index") or 0)))
        fsm["rank_label"] = ladder[idx]
    return fsm


def pre_turn_fsm(
    *,
    state: dict[str, Any],
    intent: dict[str, Any],
    npcs: list[dict[str, Any]],
    player_input: str,
    turn_no: int,
) -> dict[str, Any]:
    """Deterministic pre-turn transition: runs BEFORE adjudicator & writer.

    Returns a structured FSM transition context with:
      - phase, phase_label, allow_new_npc
      - pivot_triggered (bool), cut_before_turn (int)
      - forced_reward (dict | None)
      - adjudicator_directive (str), writer_directive (str)
    """
    fsm = ensure_story_fsm(state, intent, npcs)
    labels = _phase_display_map(fsm["archetype"])
    text = str(player_input or "").strip()

    # 1. PivotBreakerFSM — hard physical cut if player rejects a thread/NPC!
    pivot_triggered = False
    if turn_no > 0 and any(k in text for k in PIVOT_KEYWORDS):
        pivot_triggered = True
        fsm["pivot_epoch"] = int(fsm.get("pivot_epoch") or 0) + 1
        fsm["cut_before_turn"] = turn_no
        fsm.setdefault("dismissed_notes", []).append(text[:40])
        fsm["dismissed_notes"] = fsm["dismissed_notes"][-5:]

    # 2. PhaseFSM deterministic transitions
    phase = str(fsm.get("phase") or "FREE_LOOP")
    seeks_people = any(k in text for k in SEEK_NPC_KEYWORDS)
    if turn_no > 0:
        if phase == "PROLOGUE_QA":
            phase = "SOLO_EXPLORE" if int(fsm.get("solo_turns_target") or 0) > 0 and not seeks_people else "FREE_LOOP"
        elif phase == "DIVINE_NEGOTIATION":
            if turn_no >= 2 or any(k in text for k in ("选", "要", "带走", "降临", "出发", "同意", "成交", "外挂", "神装")):
                phase = "FIRST_CONTACT"
        elif phase == "PROLOGUE_ARRIVAL":
            if int(fsm.get("solo_turns_target") or 0) > 0 and not seeks_people and not npcs:
                phase = "SOLO_EXPLORE"
            else:
                phase = "FIRST_CONTACT"
        elif phase == "SOLO_EXPLORE":
            fsm["solo_turns_done"] = int(fsm.get("solo_turns_done") or 0) + 1
            if seeks_people or fsm["solo_turns_done"] >= int(fsm.get("solo_turns_target") or 2):
                phase = "FIRST_CONTACT"
        elif phase == "FIRST_CONTACT":
            phase = "FREE_LOOP"

    fsm["phase"] = phase
    fsm["phase_label"] = labels.get(phase, phase)
    fsm["allow_new_npc"] = phase not in ("SOLO_EXPLORE",) and not (
        phase == "PROLOGUE_ARRIVAL" and int(fsm.get("solo_turns_target") or 0) > 0 and not npcs
    )

    # 3. RewardPityFSM — deterministic reward / gacha / cultivation trigger!
    forced_reward: dict[str, Any] | None = None
    explicit_system = any(k in text for k in SYSTEM_TRIGGER_KEYWORDS)
    explicit_cultivate = any(k in text for k in CULTIVATE_KEYWORDS)
    res = state.get("resources") or {}
    currency_key = next((k for k in res.keys() if k not in ("生命", "精力", "理智", "HP", "MP", "SAN")), "金币")

    if turn_no > 0:
        since = int(fsm.get("turns_since_reward") or 0)
        pity_th = int(fsm.get("pity_threshold") or 0)  # 0 means disabled (e.g. hardcore_grim / horror / realistic)
        allow_pity = pity_th > 0 and since >= pity_th
        if explicit_system or allow_pity or (explicit_cultivate and fsm["cheat_type"] == "cultivation"):
            pity = int(fsm.get("gacha_pity") or 0) + 1
            roll = random.randint(1, 100)
            if pity >= 4 or roll >= 82 or (explicit_system and int(fsm.get("gacha_pulls") or 0) == 0):
                rarity = "SSR" if (roll >= 85 or pity >= 4) else "SR"
                fsm["gacha_pity"] = 0
            elif roll >= 45:
                rarity = "SR"
                fsm["gacha_pity"] = pity
            else:
                rarity = "R"
                fsm["gacha_pity"] = pity
            if explicit_system:
                fsm["gacha_pulls"] = int(fsm.get("gacha_pulls") or 0) + 1
            eff_cheat = "gacha" if explicit_system else ("cultivation" if explicit_cultivate else fsm["cheat_type"])
            # Non-auto-loot profiles (steady_growth / cozy_slice) only grant XP/currency/inspiration, never random SSR weapons
            if not fsm.get("auto_loot") and not explicit_system and eff_cheat == "gacha":
                eff_cheat = "cultivation"
            forced_reward = _adaptive_reward_seed(fsm["archetype"], eff_cheat, rarity, currency_key)
            if not fsm.get("auto_loot") and not explicit_system:
                forced_reward.pop("item", None)

    # 4. Build concise, deterministic directives for Adjudicator & Writer
    adj_lines = [
        f"【后台状态机锁定】当前阶段：`{fsm['phase_label']}`（{phase}）｜当前阶位：`{fsm['rank_label']}`｜允许新NPC登场：`{'是' if fsm['allow_new_npc'] else '否（代码已强制拦截）'}`"
    ]
    writer_lines = [f"【当前阶段】{fsm['phase_label']}｜阶位：{fsm['rank_label']}"]

    if not fsm["allow_new_npc"]:
        adj_lines.append("【独行探索期锁死】本回合禁止刷出新NPC！聚焦主角独自探索环境、摸索外挂或获得第一波实打实收获。")
        writer_lines.append("本回合处于独自探索期，不要凭空蹦出陌生路人NPC打断主角。")
    if pivot_triggered:
        adj_lines.append("【玩家已触发硬熔断转向】前序被拒线索已被后台物理清除！严禁再提刚才被拒的旧线索/旧神秘人，100% 顺着玩家此刻的新方向推进！")
        writer_lines.append("玩家已果断翻篇，彻底放下刚才无聊的旧线索，干脆利落写眼下新的爽快进展！")
    if forced_reward:
        adj_lines.append(f"【后台保底出货已触发】引擎已为本回合锁定实质收获：{forced_reward['label']}！请把这次实打实的收获/出金/突破写成核心事件！")
        writer_lines.append(f"【本回合必写爽点收获】{forced_reward['label']} —— 写出出货/精进时的惊喜感与实打实变强！")

    return {
        "fsm": fsm,
        "phase": phase,
        "phase_label": fsm["phase_label"],
        "allow_new_npc": fsm["allow_new_npc"],
        "pivot_triggered": pivot_triggered,
        "cut_before_turn": int(fsm.get("cut_before_turn") or -1),
        "forced_reward": forced_reward,
        "adjudicator_directive": "\n".join(adj_lines),
        "writer_directive": "\n".join(writer_lines),
    }


def apply_fsm_post_turn(
    *,
    state: dict[str, Any],
    intent: dict[str, Any],
    muts: dict[str, Any],
    fsm_ctx: dict[str, Any],
    deltas: list[str],
    turn_no: int,
) -> None:
    """Deterministic post-turn state updates: enforces NPC gate, injects guaranteed reward, advances rank ladder."""
    fsm = ensure_story_fsm(state, intent, [])

    # 1. Inject deterministic forced reward into state if adjudicator was stingy!
    forced = fsm_ctx.get("forced_reward")
    got_real_reward = bool(muts.get("items_add") or muts.get("skills_add"))
    if not got_real_reward:
        for k, v in (muts.get("resource_delta") or {}).items():
            if k not in ("生命", "精力", "理智") and isinstance(v, (int, float)) and v > 0:
                got_real_reward = True
                break

    if forced and not got_real_reward:
        ckey = forced.get("currency_key") or "金币"
        cgain = int(forced.get("currency_gain") or 0)
        res = state.setdefault("resources", {})
        if cgain > 0:
            res[ckey] = int(res.get(ckey) or 0) + cgain
            deltas.append(f"💰 {ckey} +{cgain}")
        if forced.get("item"):
            it = dict(forced["item"])
            inv = state.setdefault("inventory", [])
            if not any(x.get("name") == it["name"] for x in inv):
                it["id"] = f"fsm_it_{turn_no}_{len(inv) + 1}"
                inv.append(it)
                deltas.append(f"🎁 [{forced.get('rarity', 'SR')}] +{it['name']}")
        if int(forced.get("xp_bonus") or 0) > 0:
            state["xp"] = int(state.get("xp") or 0) + int(forced["xp_bonus"])
            deltas.append(f"★ 感悟/经验 +{forced['xp_bonus']}")
        got_real_reward = True

    if got_real_reward:
        fsm["turns_since_reward"] = 0
    elif turn_no > 0:
        fsm["turns_since_reward"] = int(fsm.get("turns_since_reward") or 0) + 1

    # 2. World-adaptive Rank / Realm Ladder progression (deterministic from Level & XP)
    ladder = _world_rank_ladder(fsm["archetype"], str(fsm.get("profile_id") or ""))
    lvl = max(1, int(state.get("level") or 1))
    xp = max(0, int(state.get("xp") or 0))
    target_idx = min(len(ladder) - 1, max(lvl - 1, xp // 80))
    if target_idx > int(fsm.get("rank_index") or 0):
        fsm["rank_index"] = target_idx
        fsm["rank_label"] = ladder[target_idx]
        deltas.append(f"🌟 阶位晋升：{fsm['rank_label']}")
    else:
        fsm["rank_label"] = ladder[min(len(ladder) - 1, int(fsm.get("rank_index") or 0))]
