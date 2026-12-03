"""Wuji 2.0 Interactive Multi-Turn Transmigration State Machine (MigrationFSM).

Combines:
1. Classic Chinese webnovel & light-novel opening craft (*莽荒纪* modern-world -> 地府轮回 -> 投胎降生,
   *诡秘之主* grounding contrast, *美好世界* goddess transit, *骨王* shutdown countdown).
2. Wuji 1.0's proven 6-phase `migration_contract.py` + Nelson & Mateas Drama Manager ladder
   (`hint -> temporer -> causer -> re-enabler`) so the player genuinely PLAYS in the real modern world
   and transit space without ever getting permanently stuck or silently skipped.
"""
from __future__ import annotations

from typing import Any

# 6 deterministic phases
PHASE_ORIGIN_LIFE = 0    # 现实世界起步
PHASE_APPROACH = 1       # 异象/变故逼近
PHASE_THRESHOLD = 2      # 阈限触发瞬间
PHASE_IN_TRANSIT = 3     # 跨界中转/轮回/神明空间
PHASE_FIRST_LANDING = 4  # 首次落地异界睁眼
PHASE_ARRIVED = 5        # 已彻底落地，交还主循环

PHASE_NAMES: dict[int, str] = {
    0: "现实世界·日常起步",
    1: "现实世界·异象逼近",
    2: "跨界阈限·变故触发",
    3: "界外中转·轮回/赐福",
    4: "初临异界·落地睁眼",
    5: "已入异界",
}

BUDGET_BY_PACE: dict[str, int] = {
    "short": 3,
    "medium": 5,
    "long": 6,
}

# Player proactively engaging the crossing / transit trigger advances phase immediately
ENGAGE_CROSSING_KEYWORDS = (
    "碰", "摸", "拿起", "打开", "翻开", "走进", "踏入", "跳进", "冲上去", "救",
    "接受", "同意", "签", "选外挂", "挑外挂", "选这个", "带走", "投胎", "转世",
    "不喝", "打翻", "孟婆汤", "穿越", "降临", "出发", "确认", "倒计时", "等待归零",
    "看女娲图", "观想", "审功德",
)


def is_detailed_crossing(intent: dict[str, Any]) -> bool:
    """Returns True when this session should run the multi-turn real-world transmigration arc."""
    entry_mode = str(intent.get("entry_mode") or "native")
    start_mode = str(intent.get("start_mode") or "fresh")
    crossing_mode = str(intent.get("crossing_mode") or "").strip().lower()
    if entry_mode not in ("trans", "game") or start_mode == "qa":
        return False
    if crossing_mode == "fast":
        return False
    if crossing_mode == "detailed":
        return True
    # Legacy / unspecified crossing_mode: respect custom_brief that already starts post-landing
    brief = str(intent.get("custom_brief") or "")
    if any(k in brief for k in ("苏醒", "醒来", "落地", "开局就在", "睁眼")):
        return False
    return True


def default_origin_location(isekai_trope: str, entry_mode: str) -> str:
    """Provides a grounded modern-world starting location for Turn 0 (ORIGIN_LIFE)."""
    if entry_mode == "game" or isekai_trope == "game_shutdown":
        return "现实世界 · 深夜电脑桌前"
    return {
        "underworld": "现实世界 · 深夜街角/病房外",
        "goddess": "现实世界 · 雨夜便利店外",
        "summon": "现实世界 · 傍晚图书馆/教室",
        "world_voice": "现实世界 · 下班路上的十字路口",
    }.get(isekai_trope, "现实世界 · 城市日常一隅")


def _trope_phase_beats(trope: str, entry_mode: str, target_world: str) -> dict[int, tuple[str, str]]:
    """Returns {phase: (adjudicator_hint, writer_hint)} tailored to the chosen trope."""
    if trope == "underworld":
        return {
            0: (
                "【现实世界起手（莽荒纪式）】主角还在现代现实世界！用 1 幕干脆立住现代人身份、性格与眼前的日常/困境（绝不剧透修仙或异界！），结尾自然埋下一个即将引发变故的现实处境。",
                "【阶段0：现实世界起步（莽荒纪式）】纯粹写现代现实世界！用具体现代细节（手机光、雨声、街景或病痛/奔波）立住主角的性格与坚韧，**严禁提前出现异世界或修仙设定**。",
            ),
            1: (
                "【现实变故逼近】现代世界突发危机或生死抉择（如失控车辆冲向路人、突发重病昏厥或意外险情），把选择权交到主角手里。",
                "【阶段1：现实变故逼近】写现实里的突发险情逼近（节奏紧凑、动作画面感强），让玩家决定如何应对或挺身而出。",
            ),
            2: (
                "【跨界阈限·生死一瞬】现实世界的最后一瞬！主角迎向变故或大限将至，意识脱离肉身，四周声响抽离，幽暗苍茫的接引之路在脚下浮现。",
                "【阶段2：生死阈限】用克制而有分量的短句写现代生命的最后一瞬，意识抽离、天地骤暗，一条通往幽冥/轮回的古道在眼前展开。",
            ),
            3: (
                "【界外中转·地府轮回（莽荒纪高光幕！）】主角魂入幽冥地府，见判官审前生功德、观古殿奇图（如观想图/残碑）顿悟灵光，并面临轮回池/孟婆汤前的突发变故或抉择——带记忆与天赋转世！本回合停在转世/投胎前，让玩家做出关键选择（看图/讨赏/避开孟婆汤）。",
                "【阶段3：地府轮回·带记忆投胎】像《莽荒纪》前两章一样写出宏大又干脆的地府高光！判官点出前生功德、给出投胎机缘或奇图观想，孟婆庄/轮回道前突生变数，停在玩家做决定的一刻。",
            ),
            4: (
                f"【首次落地·初临「{target_world}」】穿过轮回/光幕，主角正式在「{target_world}」睁开眼（转世降生/觉醒苏醒）！把本回合全部留给新世界的第一眼震撼、新身份反差与现代灵魂的真实感触。",
                f"【阶段4：初临「{target_world}」第一眼】穿越完成！重点详写睁眼看到「{target_world}」第一眼的视觉与感官冲击（空气、声音、新身体、四周异界景象），保留现代人灵魂的清醒与反差！",
            ),
        }
    if trope == "goddess":
        return {
            0: (
                "【现实世界起手】主角还在现代现实世界！写一段生动接地气的现代日常（如深夜买完泡面走出便利店、加班回家路上），完全不剧透异界。",
                "【阶段0：现实世界起步】写鲜活接地气的现代日常画面（便利店灯光、手机消息、夜风），立住现代人手感，不提前剧透异世界。",
            ),
            1: (
                "【现实变故逼近】街角或眼前出现令人啼笑皆非又千钧一发的意外前兆（如失控货车/飞驰电瓶车/高空坠物），逼近主角。",
                "【阶段1：意外逼近】节奏突然拉紧，写出荒诞又真实的现实危机逼近，让玩家做出反应。",
            ),
            2: (
                "【跨界阈限·意外退场】现实世界骤然定格、白光吞没视野，下一瞬主角已坐在一张摆着折叠桌的纯白/星空空间里。",
                "【阶段2：跨界一瞬】利落完成现实退场，视野切入纯白/星空转生空间，对面响起一个鲜活神明的声音。",
            ),
            3: (
                "【界外中转·面见神明挑外挂】性格鲜明的转生神明/女神交代你离世的离谱经过，摊开 3 个好玩又强力的专属外挂/神装任你挑选（也留出讨价还价或拐走神明的余地）！本回合停在神明空间等玩家挑外挂。",
                "【阶段3：面见神明·挑外挂】轻快密集对白！神明吐槽/愧疚说明退场经过，摆出 3 个具体诱人的外挂/神装，停在神明空间等玩家挑外挂或提过分条件。",
            ),
            4: (
                f"【首次落地·降临「{target_world}」】传送光柱落下，主角带着刚选好的外挂正式落地「{target_world}」！重点写异世界第一眼的新鲜感与反差。",
                f"【阶段4：正式降临「{target_world}」】光柱散去，脚踩异世界土地！写出新世界第一眼的空气、喧嚣、建筑与手里刚到手外挂的实感。",
            ),
        }
    if entry_mode == "game" or trope == "game_shutdown":
        return {
            0: (
                "【现实世界起手·停服前夜】主角正坐在现代电脑/游戏舱前，距离陪伴多年的游戏正式停服只剩最后几分钟。先让玩家在游戏里最后逛逛、看一眼角色面板或和老NPC道别。",
                "【阶段0：停服前夜】写现代房间里的屏幕微光、耳机音效与游戏内最后几分钟的静谧感伤，画面克制真实。",
            ),
            1: (
                "【倒计时逼近】停服倒计时跳入最后 30 秒，世界频道刷满告别，原本固定循环的 NPC 突然露出一瞬反常的眼神或动作。",
                "【阶段1：最后倒计时】倒计时滴答逼近，游戏里闪过一丝不合常理的真实细节（风声、NPC 的反常停顿），拉起悬念。",
            ),
            2: (
                "【阈限触发·倒计时归零】00:00:00！预想中的掉线黑屏没有出现，反而一阵失重眩晕涌来，UI 菜单消失，鼻尖闻到了真实的空气味！",
                "【阶段2：归零瞬间】00:00:00 没掉线！写感官从屏幕切换为真实肉身的瞬间震撼：温度、风声、呼吸与心跳骤然清晰。",
            ),
            3: (
                "【规则重塑·系统真身化】主角确认自己真的被卷入了游戏化异世界，旧日系统面板/技能栏以全新真实规则在眼前浮现，原本呆板的 NPC 突然活生生开口。",
                "【阶段3：系统觉醒与异变】写出技能/面板真实化的震撼与现代玩家的兴奋吐槽，确认眼前已不再是游戏。",
            ),
            4: (
                f"【首次落地·踏入真实的「{target_world}」】正式以真身立于「{target_world}」的据点/街道，展开第一幕真实冒险！",
                f"【阶段4：真身降临「{target_world}」】镜头拉开，呈现活生生的「{target_world}」第一眼全景与眼前的第一个真实互动。",
            ),
        }
    if trope == "summon":
        return {
            0: (
                "【现实世界起手】主角正在现代图书馆/教室/街头过着普通日常，视线落在一本古怪旧书或脚下隐约泛光的纹路上。",
                "【阶段0：现实世界起步】接地气的现代日常画面，顺手埋下一个微微发烫/发光的异样细节，不提前剧透异世界。",
            ),
            1: (
                "【召唤前兆逼近】古书自动翻页或地面浮现繁复法阵微光，周围声音变远，空气泛起静电般的刺痛。",
                "【阶段1：召唤前兆】现代空间的静谧被法阵微光与失重感打破，让玩家决定躲避、触碰或抓住身边物件。",
            ),
            2: (
                "【阈限触发·强光拉扯】法阵轰然亮起，脚下失空，白光吞没现代房间，空间撕扯着把主角拽向未知彼端。",
                "【阶段2：跨界拉扯】干脆利落的强光与失重感，现代世界在身后褪色，耳畔传来陌生语言与宏大殿堂的回响。",
            ),
            3: (
                "【界外中转·王宫召唤与鉴定】强光散去，主角落在宏大召唤阵中央，水晶球把你的隐藏逆天技能误判成“无用废职”，贵族与同伴流露轻视——但只有你看见了下面那行离谱隐藏词条！",
                "【阶段3：王宫召唤·测废反差】经典测废名场面！水晶球误判、贵族嗤笑与你独见的隐藏逆天词条形成强烈反差，留给玩家当场怼人/装傻/离场的选择。",
            ),
            4: (
                f"【首次落地·正式踏入「{target_world}」】走出召唤殿堂或稳住局面，真正看清「{target_world}」的风貌与属于你的起步之路！",
                f"【阶段4：初临「{target_world}」】真正踏入「{target_world}」的天空下，写出新世界第一眼的广阔感与手握底牌的底气。",
            ),
        }
    # Default: world_voice or free transmigration
    transit_adj = (
        "【界外中转·世界之声觉醒】失重与白光之中，冰冷空灵的【世界之声】回应你的执念，接连刷屏赐予离谱独有技能与体质重塑！"
        if trope == "world_voice"
        else "【界外中转·跨界通道】在光影交错的界隙/通道中，原世界记忆与新世界法则剧烈碰撞，你的专属天赋/金手指在此刻凝形觉醒！"
    )
    transit_w = (
        "【阶段3：世界之声刷屏】穿插 2–3 条干脆的【告。获得独有技能……】提示，写出临终执念化为神技的爽感！"
        if trope == "world_voice"
        else "【阶段3：跨界通道·天赋凝形】用极富画面感的短句写穿过界隙的失重感与金手指/天赋觉醒的一瞬，绝不拖泥带水。"
    )
    return {
        0: (
            "【现实世界起手】主角此刻还在货真价实的现代现实世界！用 1 幕具体生活画面立住主角身份、性格与当下日常（绝不提前剧透异世界！）。",
            "【阶段0：现实世界起步】纯粹写现代现实世界！用接地气的日常细节立住主角现代人底色，**严禁提前出现异世界设定**。",
        ),
        1: (
            "【现实异象逼近】现代日常里出现一个清晰的跨界异常（如奇异古物发烫、深夜站台出现不存在的列车、天空裂纹或突发险情），留给玩家探查或应对的空间。",
            "【阶段1：异象逼近】在真实现代背景里切入一个具体可触碰的异象细节，制造悬念，把主动权交给玩家。",
        ),
        2: (
            "【跨界阈限·变故触发】异象全面爆发或生死一瞬到来，现实世界的边界彻底崩解，把主角卷入跨界漩涡。",
            "【阶段2：跨界阈限】节奏陡然加快，写现代世界在眼前崩解/拉远、跨过生死或空间门槛的瞬间。",
        ),
        3: (transit_adj, transit_w),
        4: (
            f"【首次落地·初临「{target_world}」】跨界完成，主角正式在「{target_world}」睁开眼！把本回合留给新世界第一眼的感官冲击与现代人视角的反差。",
            f"【阶段4：初临「{target_world}」第一眼】落地睁眼！重点写「{target_world}」第一眼的空气、光线、声音与新处境，保留现代灵魂的清醒吐槽。",
        ),
    }


def init_migration_state(intent: dict[str, Any], pace: str = "medium") -> dict[str, Any]:
    """Initializes the deterministic 6-phase MigrationFSM dict stored inside state['story_fsm']['migration']."""
    active = is_detailed_crossing(intent)
    total = BUDGET_BY_PACE.get(str(pace or "medium"), 5)
    return {
        "active": active,
        "phase": PHASE_ORIGIN_LIFE if active else PHASE_ARRIVED,
        "phase_label": PHASE_NAMES[PHASE_ORIGIN_LIFE] if active else PHASE_NAMES[PHASE_ARRIVED],
        "budget_total": total,
        "turns_used": 0,
        "turns_left": total if active else 0,
        "dm_actions": [],
        "forced": False,
        "landed_turn": -1 if active else 0,
    }


def step_migration_fsm(
    *,
    mig: dict[str, Any],
    state: dict[str, Any],
    intent: dict[str, Any],
    player_input: str,
    turn_no: int,
) -> dict[str, Any]:
    """Advances the 6-phase MigrationFSM deterministically before Adjudicator & Writer run.

    Returns a context dict with:
      - active (bool), phase (int), phase_label (str)
      - dm_actions (list[str]): subset of ['hint', 'temporer', 'causer']
      - just_landed (bool): True on the exact turn transitioning into FIRST_LANDING
      - adjudicator_note (str), writer_note (str)
    """
    if not mig.get("active"):
        return {
            "active": False,
            "phase": PHASE_ARRIVED,
            "phase_label": PHASE_NAMES[PHASE_ARRIVED],
            "dm_actions": [],
            "just_landed": False,
            "adjudicator_note": "",
            "writer_note": "",
        }

    phase = int(mig.get("phase", PHASE_ORIGIN_LIFE))
    total = max(3, int(mig.get("budget_total", 5)))
    text = str(player_input or "").strip()
    trope = str(intent.get("isekai_trope") or "")
    entry_mode = str(intent.get("entry_mode") or "trans")
    target_world = str(intent.get("world_name") or "异世界")
    prev_phase = phase

    if turn_no == 0:
        phase = PHASE_ORIGIN_LIFE
        mig["turns_used"] = 0
    elif phase < PHASE_ARRIVED:
        mig["turns_used"] = int(mig.get("turns_used") or 0) + 1
        engaged = any(k in text for k in ENGAGE_CROSSING_KEYWORDS)

        if phase == PHASE_FIRST_LANDING:
            # Already had our dedicated FIRST_LANDING turn -> now fully ARRIVED (re-enabler!)
            phase = PHASE_ARRIVED
            mig["active"] = False
        elif total <= 3:
            # Short pace: T0 ORIGIN -> T1 THRESHOLD/IN_TRANSIT -> T2 FIRST_LANDING -> T3 ARRIVED
            if phase == PHASE_ORIGIN_LIFE:
                phase = PHASE_IN_TRANSIT if engaged else PHASE_THRESHOLD
            elif phase in (PHASE_APPROACH, PHASE_THRESHOLD):
                phase = PHASE_IN_TRANSIT
            elif phase == PHASE_IN_TRANSIT:
                phase = PHASE_FIRST_LANDING
        else:
            # Medium/Long pace: smooth 1-step progression with budget guarantee
            left_after = total - mig["turns_used"]
            if left_after <= 0:
                # Causer: budget exhausted -> guarantee landing now (never stall!)
                phase = PHASE_FIRST_LANDING
                mig["forced"] = True
            elif left_after == 1 and phase < PHASE_IN_TRANSIT:
                phase = PHASE_IN_TRANSIT
            elif engaged:
                phase = min(PHASE_FIRST_LANDING, phase + 1)
            else:
                # Natural progression so the player smoothly moves from real world -> transit -> landing
                if phase == PHASE_ORIGIN_LIFE:
                    phase = PHASE_APPROACH
                elif phase == PHASE_APPROACH:
                    phase = PHASE_THRESHOLD
                elif phase == PHASE_THRESHOLD:
                    phase = PHASE_IN_TRANSIT
                elif phase == PHASE_IN_TRANSIT:
                    phase = PHASE_FIRST_LANDING

    turns_left = max(0, total - int(mig.get("turns_used") or 0))
    mig["phase"] = phase
    mig["phase_label"] = PHASE_NAMES.get(phase, "已入异界")
    mig["turns_left"] = turns_left

    just_landed = (prev_phase < PHASE_FIRST_LANDING) and (phase == PHASE_FIRST_LANDING)
    if just_landed:
        mig["landed_turn"] = turn_no
        target_loc = str(intent.get("target_location") or f"{target_world}·初临之地")
        state["location"] = target_loc

    # Re-enabler: once phase >= FIRST_LANDING, all DM migration locks release
    dm_actions: list[str] = []
    if phase < PHASE_FIRST_LANDING:
        if turns_left <= total / 2:
            dm_actions.append("hint")
        if turns_left <= 2:
            dm_actions.append("temporer")
        if turns_left <= 0 or mig.get("forced"):
            dm_actions.append("causer")
    mig["dm_actions"] = dm_actions

    if phase >= PHASE_ARRIVED:
        return {
            "active": False,
            "phase": PHASE_ARRIVED,
            "phase_label": PHASE_NAMES[PHASE_ARRIVED],
            "dm_actions": [],
            "just_landed": False,
            "adjudicator_note": "",
            "writer_note": "",
        }

    beats = _trope_phase_beats(trope, entry_mode, target_world)
    adj_beat, w_beat = beats.get(phase, beats[PHASE_FIRST_LANDING])

    adj_parts = [f"【多回合穿越状态机 · 阶段 {phase}/4：{mig['phase_label']}（剩余预算 {turns_left} 回合）】\n{adj_beat}"]
    w_parts = [f"【穿越阶段 {phase}/4：{mig['phase_label']}】\n{w_beat}"]

    if phase < PHASE_IN_TRANSIT:
        adj_parts.append("【现实世界硬约束】主角此刻**仍在现实世界**，严禁提前刷出异世界货币、魔物或异界NPC！")
        w_parts.append("【现实世界约束】主角此刻仍在现代现实世界，保持纯粹现代语境与真实日常感，不要提前剧透异世界！")
    if "hint" in dm_actions and "causer" not in dm_actions:
        w_parts.append("【DM Hint】结尾行动选项里，**必须有一个具体指向眼前异象/变故/跨界入口的行动**，其余选项照常。")
    if "temporer" in dm_actions:
        adj_parts.append("【DM Temporer 临时压制】穿越预算紧张，本回合**禁止开启新的现实无关支线**（如新职场麻烦/邻里纠纷），集中推进跨界进程。")
    if just_landed:
        adj_parts.append(f"【正式跨界落地】主角已正式抵达「{state.get('location')}」！本回合专心写异界落地第一眼，不堆设定墙。")

    return {
        "active": True,
        "phase": phase,
        "phase_label": mig["phase_label"],
        "dm_actions": dm_actions,
        "just_landed": just_landed,
        "adjudicator_note": "\n".join(adj_parts),
        "writer_note": "\n".join(w_parts),
    }
