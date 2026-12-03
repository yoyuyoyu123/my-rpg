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
import re
from typing import Any

from app.engine.migration_fsm import (
    PHASE_FIRST_LANDING,
    init_migration_state,
    step_migration_fsm,
)
from app.engine.naming import classify_spoken
from app.engine.webnovel_blueprints import init_arc_loop, step_arc_loop

PURPOSE_REPEAT_RATIO = 0.45  # Calibrated from 1.0 story_planner.py (positive >= 0.567 vs negative <= 0.139)

REFUSAL_KEYWORDS = (
    "拒绝", "不去", "不接", "不要", "不参与", "算了", "不管了", "懒得管", "谁在乎", "没兴趣",
)
PROMISE_KEYWORDS = (
    "答应", "接受委托", "成交", "一言为定", "我保证", "接下任务", "我同意",
)

ELLIPSIS_KEYWORDS = (
    "快进", "跳过这几天", "跳过这段", "直接到明天", "睡到天亮", "一觉睡到",
    "闭关一周", "闭关一个月", "过了几天", "直接快进", "次日",
)
SUMMARY_KEYWORDS = (
    "赶路去", "走去", "返回", "回到", "一路前往", "路上无事", "例行", "照常去",
)


def _bigrams(text: str) -> set[str]:
    s = re.sub(r"[\s，。、；：,.;:「」【】()（）!?！？—\-]", "", str(text or ""))
    return {s[i : i + 2] for i in range(len(s) - 1)}


def bigram_jaccard(a: str, b: str) -> float:
    """1.0-calibrated Chinese character 2-gram Jaccard overlap in [0.0, 1.0]."""
    ga, gb = _bigrams(a), _bigrams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def infer_genette_duration(player_input: str, has_active_encounter: bool) -> str:
    """Genette 3-tier narrative duration: 'ellipsis' (skip) | 'summary' (compress) | 'scene' (full)."""
    if has_active_encounter:
        return "scene"
    text = str(player_input or "").strip()
    if any(k in text for k in ELLIPSIS_KEYWORDS):
        return "ellipsis"
    if len(text) <= 28 and any(k in text for k in SUMMARY_KEYWORDS):
        return "summary"
    return "scene"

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
            "release_threshold": 9.9,  # Disabled
            "tension_low": 0.45,
            "tension_high": 0.80,
            "auto_loot": False,
            "allow_mystery": True,
        }
    if any(k in blob for k in ("抽卡", "扭蛋", "盲盒", "系统流", "无敌", "爽文", "爽快热血", "废柴逆袭", "扮猪吃虎", "满级无敌")):
        return {
            "id": "power_fantasy",
            "label": "爽文/外挂成长",
            "pity_threshold": 2,
            "release_threshold": 0.55,
            "tension_low": 0.35,
            "tension_high": 0.68,
            "auto_loot": True,
            "allow_mystery": False,
        }
    if any(k in blob for k in ("温馨", "治愈", "种田", "美食", "慢生活", "日常", "经营", "校园", "modernlife")):
        return {
            "id": "cozy_slice",
            "label": "轻松/温馨日常",
            "pity_threshold": 3,
            "release_threshold": 0.68,
            "tension_low": 0.10,
            "tension_high": 0.35,
            "auto_loot": False,
            "allow_mystery": False,
        }
    if any(k in blob for k in ("稳健发育", "凡人稳步积累", "熟练度", "修炼", "平稳", "从出生重新成长")):
        return {
            "id": "steady_growth",
            "label": "平稳扎实升级",
            "pity_threshold": 3,
            "release_threshold": 0.78,  # Longer buildup -> bigger breakthrough (我吃西红柿式)
            "tension_low": 0.22,
            "tension_high": 0.55,
            "auto_loot": False,
            "allow_mystery": False,
        }
    return {
        "id": "balanced_adventure",
        "label": "标准自由冒险",
        "pity_threshold": 4,
        "release_threshold": 0.72,
        "tension_low": 0.28,
        "tension_high": 0.62,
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
        mig_init = init_migration_state(intent, pace=str(intent.get("pace") or "medium"))
        if start_mode == "qa":
            init_phase = "PROLOGUE_QA"
        elif mig_init["active"]:
            init_phase = "MIGRATION_ARC"
        elif trope == "goddess":
            init_phase = "DIVINE_NEGOTIATION"
        else:
            init_phase = "PROLOGUE_ARRIVAL"
        fsm = {
            "phase": init_phase,
            "phase_label": mig_init["phase_label"] if mig_init["active"] else labels.get(init_phase, init_phase),
            "migration": mig_init,
            "arc_loop": init_arc_loop(intent, state),
            "archetype": archetype,
            "cheat_type": cheat_type,
            "profile_id": profile["id"],
            "profile_label": profile["label"],
            "auto_loot": profile["auto_loot"],
            "solo_turns_done": 0,
            "solo_turns_target": 2 if (start_mode == "fresh" and trope not in ("goddess", "summon")) else 0,
            "turns_since_reward": 0,
            "pity_threshold": profile["pity_threshold"],
            "potential": 0.15,  # Continuous Payoff Potential Energy P(t) in [0.0, 1.0]
            "release_threshold": profile["release_threshold"],
            "tension": round((profile["tension_low"] + profile["tension_high"]) / 2.0, 2),
            "tension_low": profile["tension_low"],
            "tension_high": profile["tension_high"],
            "beat_mode": "scene",  # 'scene' (action/progress) <-> 'sequel' (breather/daily/bonding)
            "narration_duration": "scene",  # Genette: 'scene' | 'summary' | 'ellipsis'
            "recent_summaries": [],
            "repeat_streak": 0,
            "gacha_pity": 0,
            "gacha_pulls": 0,
            "rank_index": 0,
            "rank_label": ladder[0],
            "pivot_epoch": 0,
            "cut_before_turn": -1,
            "dismissed_notes": [],
            "commitments": [],  # Structured hard commitments: [{kind: refusal|promise, text, turn, hard: true}]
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
        fsm["release_threshold"] = profile["release_threshold"]
        fsm["tension_low"] = profile["tension_low"]
        fsm["tension_high"] = profile["tension_high"]
        fsm.setdefault("potential", 0.15)
        fsm.setdefault("tension", round((profile["tension_low"] + profile["tension_high"]) / 2.0, 2))
        fsm.setdefault("beat_mode", "scene")
        fsm.setdefault("narration_duration", "scene")
        fsm.setdefault("recent_summaries", [])
        fsm.setdefault("repeat_streak", 0)
        fsm.setdefault("commitments", [])
        if "migration" not in fsm:
            fsm["migration"] = init_migration_state(intent, pace=str(intent.get("pace") or "medium"))
            fsm["migration"]["active"] = False
            fsm["migration"]["phase"] = 5
        if "arc_loop" not in fsm:
            fsm["arc_loop"] = init_arc_loop(intent, state)
        fsm["phase_label"] = (
            fsm["migration"]["phase_label"]
            if fsm["migration"].get("active")
            else labels.get(fsm["phase"], fsm["phase"])
        )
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
    pacing_speed: str = "free",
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

    # 1. PivotBreakerFSM + Hard Commitments (refusal / promise) + Spoken-thought classifier
    spoken = classify_spoken(text)
    pivot_triggered = False
    if turn_no > 0 and any(k in text for k in PIVOT_KEYWORDS):
        pivot_triggered = True
        fsm["pivot_epoch"] = int(fsm.get("pivot_epoch") or 0) + 1
        fsm["cut_before_turn"] = turn_no
        fsm.setdefault("dismissed_notes", []).append(text[:40])
        fsm["dismissed_notes"] = fsm["dismissed_notes"][-5:]
    if turn_no > 0:
        comms = fsm.setdefault("commitments", [])
        if any(k in text for k in REFUSAL_KEYWORDS):
            comms.append({"kind": "refusal", "text": text[:48], "turn": turn_no, "hard": True})
        elif any(k in text for k in PROMISE_KEYWORDS):
            comms.append({"kind": "promise", "text": text[:48], "turn": turn_no, "hard": True})
        fsm["commitments"] = comms[-8:]

    # 2. MigrationFSM (multi-turn real-world -> transit -> landing) + PhaseFSM deterministic transitions
    mig_ctx = step_migration_fsm(
        mig=fsm["migration"],
        state=state,
        intent=intent,
        player_input=text,
        turn_no=turn_no,
    )
    in_pre_landing = mig_ctx["active"] and int(mig_ctx["phase"]) < PHASE_FIRST_LANDING
    phase = str(fsm.get("phase") or "FREE_LOOP")
    seeks_people = any(k in text for k in SEEK_NPC_KEYWORDS)
    if mig_ctx["active"]:
        phase = "MIGRATION_ARC"
    elif phase == "MIGRATION_ARC":
        # Migration just finished (re-enabler): hand off cleanly to target-world loop
        phase = "SOLO_EXPLORE" if int(fsm.get("solo_turns_target") or 0) > 0 and not seeks_people and not npcs else "FIRST_CONTACT"
    elif turn_no > 0:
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
    fsm["phase_label"] = mig_ctx["phase_label"] if mig_ctx["active"] else labels.get(phase, phase)
    fsm["allow_new_npc"] = True if mig_ctx["active"] else (
        phase not in ("SOLO_EXPLORE",) and not (
            phase == "PROLOGUE_ARRIVAL" and int(fsm.get("solo_turns_target") or 0) > 0 and not npcs
        )
    )

    # 3. Continuous Potential Energy P(t), Tension PID E(t), Scene/Sequel & Genette Duration!
    forced_reward: dict[str, Any] | None = None
    explicit_system = any(k in text for k in SYSTEM_TRIGGER_KEYWORDS)
    explicit_cultivate = any(k in text for k in CULTIVATE_KEYWORDS)
    has_enc = bool((state.get("encounter") or {}).get("active"))
    duration = infer_genette_duration(text, has_enc)
    fsm["narration_duration"] = duration

    res = state.get("resources") or {}
    currency_key = next((k for k in res.keys() if k not in ("生命", "精力", "理智", "HP", "MP", "SAN", "气血", "内力", "灵力", "魔力", "神经值", "体力")), "金币")

    potential = float(fsm.get("potential") or 0.15)
    release_th = float(fsm.get("release_threshold") or 0.72)
    tension = float(fsm.get("tension") or 0.35)
    t_low = float(fsm.get("tension_low") or 0.25)
    t_high = float(fsm.get("tension_high") or 0.62)

    if turn_no > 0 and not in_pre_landing:
        # Potential builds naturally with effort, cultivation, exploration, or system triggers
        delta_p = 0.35 if explicit_system else (0.22 if explicit_cultivate else 0.16)
        potential = min(1.0, round(potential + delta_p, 2))
        fsm["potential"] = potential

        # Release payoff naturally ONLY when P(t) crosses profile's release threshold (or explicit gacha/system)
        can_release = release_th <= 1.0 and potential >= release_th
        if explicit_system or can_release:
            pity = int(fsm.get("gacha_pity") or 0) + 1
            roll = random.randint(1, 100) + int((potential - 0.5) * 35)  # Higher buildup -> better breakthrough!
            if pity >= 4 or roll >= 85 or (explicit_system and int(fsm.get("gacha_pulls") or 0) == 0):
                rarity = "SSR" if (roll >= 88 or pity >= 4) else "SR"
                fsm["gacha_pity"] = 0
            elif roll >= 48:
                rarity = "SR"
                fsm["gacha_pity"] = pity
            else:
                rarity = "R"
                fsm["gacha_pity"] = pity
            if explicit_system:
                fsm["gacha_pulls"] = int(fsm.get("gacha_pulls") or 0) + 1
            eff_cheat = "gacha" if explicit_system else ("cultivation" if explicit_cultivate else fsm["cheat_type"])
            if not fsm.get("auto_loot") and not explicit_system and eff_cheat == "gacha":
                eff_cheat = "cultivation"
            forced_reward = _adaptive_reward_seed(fsm["archetype"], eff_cheat, rarity, currency_key)
            if not fsm.get("auto_loot") and not explicit_system:
                forced_reward.pop("item", None)

    # Tension PID error E(t): zero intervention inside [t_low, t_high]!
    t_mid = (t_low + t_high) / 2.0
    tension_error = round(t_mid - tension, 2)
    beat_mode = str(fsm.get("beat_mode") or "scene")
    if tension > t_high:
        beat_mode = "sequel"  # Too tense -> breathe, digest, chat, daily life
    elif has_enc or explicit_system or forced_reward:
        beat_mode = "scene"
    fsm["beat_mode"] = beat_mode

    # 4. Build concise, deterministic directives for Adjudicator & Writer
    repeat_streak = int(fsm.get("repeat_streak") or 0)
    adj_lines = [
        f"【后台数学状态机】阶段：`{fsm['phase_label']}`｜阶位：`{fsm['rank_label']}`｜节拍：`{'Scene行动场' if beat_mode == 'scene' else 'Sequel日常消化场'}`｜蓄力势能P={potential:.2f}｜允许新NPC：`{'是' if fsm['allow_new_npc'] else '否（代码已拦截）'}`"
    ]
    writer_lines = [f"【阶段与节拍】{fsm['phase_label']} · {fsm['rank_label']} · {'行动场' if beat_mode == 'scene' else '日常消化/互动续场'}"]

    arc_ctx: dict[str, Any] = {}
    if not mig_ctx["active"] and phase != "PROLOGUE_QA":
        arc_ctx = step_arc_loop(
            arc=fsm["arc_loop"],
            intent=intent,
            state=state,
            player_input=text,
            turn_no=turn_no,
            potential=potential,
            has_encounter=has_enc,
            forced_reward=bool(forced_reward),
            pacing_speed=pacing_speed,
        )

    if mig_ctx["adjudicator_note"]:
        adj_lines.insert(0, mig_ctx["adjudicator_note"])
    elif arc_ctx.get("adjudicator_note"):
        adj_lines.append(arc_ctx["adjudicator_note"])
    if mig_ctx["writer_note"]:
        writer_lines.insert(0, mig_ctx["writer_note"])
    elif arc_ctx.get("writer_note"):
        writer_lines.append(arc_ctx["writer_note"])

    if duration == "ellipsis":
        adj_lines.append("【热奈特时距：省略 (ellipsis)】玩家要求直接跨过这段时间！干脆跳到目标时间点并结算合理变化，不要写中间流水账。")
        writer_lines.append("【时距：省略】用 1–2 句干脆跨过等待/赶路时间，直接切入抵达或次日的新画面！")
    elif duration == "summary":
        adj_lines.append("【热奈特时距：略写 (summary)】无冲突过渡/赶路，压缩成 1–2 段直接抵达目的地。")
        writer_lines.append("【时距：略写】把赶路/过渡压缩成 1–2 句，重点写抵达后的新鲜画面与互动。")
    if beat_mode == "sequel" and not forced_reward:
        writer_lines.append("【Sequel 喘息续场】刚经历波澜，本回合放慢镜头：写消化收获、人物轻松打趣/暧昧日常或平稳修炼，不硬塞新危机。")
    if repeat_streak >= 1:
        adj_lines.append(f"【防原地打转提醒（Jaccard≥{PURPOSE_REPEAT_RATIO}，连续{repeat_streak}次）】前几回合事件高度重复！本回合必须把当前目标直接结算推进或换新场景/新人物，严禁换皮重复同一段！")
    if not fsm["allow_new_npc"]:
        adj_lines.append("【独行探索期锁死】本回合禁止刷出新NPC！聚焦主角独自探索环境、摸索外挂或获得第一波实打实收获。")
        writer_lines.append("本回合处于独自探索期，不要凭空蹦出陌生路人NPC打断主角。")
    if not spoken:
        adj_lines.append("【心理活动隔离 (spoken=False)】玩家本回合只是内心想法、未说出口！NPC 绝对听不见，严禁 NPC 对此做出回应或假装看穿心思！")
        writer_lines.append("【心理活动隔离】本回合玩家只是心里想、没说出口！任何在场 NPC 都听不见，禁止 NPC 回应主角内心戏！")
    active_refusals = [c["text"] for c in (fsm.get("commitments") or []) if c.get("kind") == "refusal"][-3:]
    if active_refusals:
        adj_lines.append("【玩家硬拒绝契约（严禁换皮拉回）】玩家已明确拒绝：" + "；".join(active_refusals))
    if pivot_triggered:
        adj_lines.append("【玩家已触发硬熔断转向】前序被拒线索已被后台物理清除！严禁再提刚才被拒的旧线索/旧神秘人，100% 顺着玩家此刻的新方向推进！")
        writer_lines.append("玩家已果断翻篇，彻底放下刚才无聊的旧线索，干脆利落写眼下新的爽快进展！")
    if forced_reward:
        adj_lines.append(f"【势能释放·实质收获】蓄力势能已达标（P={potential:.2f}），本回合兑现：{forced_reward['label']}！请把这次水到渠成的突破/出货写成高光！")
        writer_lines.append(f"【势能兑现】{forced_reward['label']} —— 写出积累后水到渠成的惊喜与变强爽感！")

    return {
        "fsm": fsm,
        "phase": phase,
        "phase_label": fsm["phase_label"],
        "allow_new_npc": fsm["allow_new_npc"],
        "pivot_triggered": pivot_triggered,
        "cut_before_turn": int(fsm.get("cut_before_turn") or -1),
        "forced_reward": forced_reward,
        "narration_duration": duration,
        "beat_mode": beat_mode,
        "spoken": spoken,
        "potential": potential,
        "tension": tension,
        "tension_error": tension_error,
        "migration": mig_ctx,
        "arc_loop": arc_ctx,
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
    event_summary: str = "",
    emotional_beat: str = "",
) -> None:
    """Deterministic post-turn updates: reward release, Potential P(t) & Tension T(t), Scene/Sequel & Jaccard anti-repeat."""
    fsm = ensure_story_fsm(state, intent, [])

    # 1. Inject deterministic forced reward into state if adjudicator was stingy!
    forced = fsm_ctx.get("forced_reward")
    got_real_reward = bool(muts.get("items_add") or muts.get("skills_add"))
    if not got_real_reward:
        for k, v in (muts.get("resource_delta") or {}).items():
            if k not in ("生命", "精力", "理智", "气血", "内力", "灵力", "魔力", "神经值", "体力") and isinstance(v, (int, float)) and v > 0:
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

    # 2. Update Potential P(t), Tension T(t), and Scene <-> Sequel breathing state!
    tension = float(fsm.get("tension") or 0.35)
    has_enc = bool((state.get("encounter") or {}).get("active"))
    if got_real_reward:
        fsm["turns_since_reward"] = 0
        fsm["potential"] = 0.08  # Energy released -> enter comfortable Sequel breather!
        fsm["beat_mode"] = "sequel"
        tension = max(0.08, round(tension - 0.14, 2))
    elif turn_no > 0:
        fsm["turns_since_reward"] = int(fsm.get("turns_since_reward") or 0) + 1
        if has_enc or any(k in emotional_beat for k in ("爆发", "冲突", "危机", "战斗")):
            tension = min(0.95, round(tension + 0.18, 2))
            fsm["beat_mode"] = "scene"
        elif fsm.get("beat_mode") == "sequel":
            tension = max(0.08, round(tension - 0.10, 2))
            fsm["beat_mode"] = "scene"  # Sequel breathed -> ready for next Scene when player acts
        else:
            tension = max(0.10, min(0.90, round(tension + 0.04, 2)))
    fsm["tension"] = tension

    # 3. 1.0 Character-Bigram Jaccard anti-repeat tracking (last 8 summaries)
    if turn_no > 0 and event_summary.strip():
        recent = list(fsm.get("recent_summaries") or [])
        max_ov = max((bigram_jaccard(event_summary, prev) for prev in recent[-6:]), default=0.0)
        if max_ov >= PURPOSE_REPEAT_RATIO:
            fsm["repeat_streak"] = int(fsm.get("repeat_streak") or 0) + 1
        else:
            fsm["repeat_streak"] = 0
        recent.append(event_summary.strip()[:120])
        fsm["recent_summaries"] = recent[-8:]

    # 4. World-adaptive Rank / Realm Ladder progression (deterministic from Level & XP)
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
