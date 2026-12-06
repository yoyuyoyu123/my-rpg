"""Core contract tests for Wuji 2.0 backend."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.engine.adjudicator import apply_event_mutations, resolve_d100_check
from app.engine.writer import split_narrative_and_options
from app.main import app
from app.research_loader import load_research_works, load_worlds, sample_research_inspirations


def test_research_loader_includes_all_551_works_and_manga():
    works = load_research_works()
    assert len(works) >= 550
    media = {w.get("medium") for w in works}
    assert "manga" in media
    insp = sample_research_inspirations("wuxia", count=3, seed=42)
    assert len(insp) == 3
    # Realistic worlds filter out supernatural noise
    hist_insp = sample_research_inspirations("history", count=3, seed=42)
    for item in hist_insp:
        joined = " ".join(item["tags"])
        assert "修仙" not in joined and "克苏鲁" not in joined


def test_worlds_strip_legacy_status_bar_and_keep_flavor():
    worlds = load_worlds()
    assert len(worlds) == 10
    fantasy = next(w for w in worlds if w["id"] == "fantasy")
    assert "【状态栏】" not in fantasy["prompt"]
    assert fantasy["flavor"]
    assert fantasy["naming"]


def test_adjudicator_mutations_and_npc_lock_levels():
    state = {
        "location": "外城渡口",
        "resources": {"生命": 20, "银两": 10},
        "resource_caps": {"生命": 20},
        "inventory": [{"id": "it_1", "name": "铜币", "quantity": 3, "category": "货币"}],
        "skills": [{"name": "客栈长拳", "proficiency": 0, "realm": "初窥门径"}],
        "status_tags": [],
    }
    npcs = [
        {"id": "n1", "name": "老周", "role": "掌柜", "speaking_style": "嗓门粗", "micro_status": "擦桌子", "attitude": 0, "lock_level": "profile", "knows": [], "memoir": ""},
        {"id": "n2", "name": "黑刀", "role": "镖头", "speaking_style": "惜字如金", "micro_status": "按刀", "attitude": -1, "lock_level": "full", "knows": [], "memoir": ""},
    ]
    clocks = [{"name": "眼前局势推进", "size": 6, "filled": 0}]
    ns, nn, nc, deltas = apply_event_mutations(
        state, npcs, clocks,
        {
            "location": "盐晶神殿广场",
            "resource_delta": {"银两": -3},
            "items_add": [{"name": "浓缩雾云", "quantity": 1, "category": "材料"}],
            "items_delta": [{"name": "铜币", "delta": -1}],
            "skill_progress": [{"name": "客栈长拳", "delta": 15, "realm": "略有小成"}],
            "status_add": ["肋侧微挫"],
            "npcs_update": [
                {"name": "老周", "role": "叛徒", "micro_status": "脸色大变", "attitude_delta": 1},
                {"name": "黑刀", "micro_status": "笑开花", "attitude_delta": 2},
            ],
            "clock_ticks": [{"name": "眼前局势推进", "delta": 2}],
            "map_discover": [{"name": "废弃地铁口", "desc": "通往地下黑市的暗道", "danger": "危险"}],
            "quest_add": [{"title": "查明滤芯失踪案", "kind": "主线", "next_step": "盘问老周"}],
            "xp_gain": 120,
            "factions_delta": [{"name": "黑水商队", "delta": 25, "note": "帮他们修好滤水阀"}],
            "encounter": {
                "active": True,
                "name": "废土伏击战",
                "round": 1,
                "enemies": [{"name": "拾荒头目", "hp": 15, "max_hp": 18, "stance": "压制", "intent": "准备齐射"}],
                "environment": ["锈蚀掩体"],
            },
        },
        turn_no=1,
    )
    assert ns["location"] == "盐晶神殿广场"
    assert ns["level"] == 2 and ns["xp"] == 20 and ns["stat_points"] == 1
    assert any(f["name"] == "黑水商队" and f["rep"] == 25 for f in ns["factions"])
    assert ns["encounter"]["active"] is True and ns["encounter"]["enemies"][0]["name"] == "拾荒头目"
    assert any(m["name"] == "废弃地铁口" for m in ns["map_nodes"])
    assert any(m["name"] == "盐晶神殿广场" and m["visited"] for m in ns["map_nodes"])
    assert any(q["title"] == "查明滤芯失踪案" and q["status"] == "active" for q in ns["quests"])
    assert ns["resources"]["银两"] == 7
    assert any(x["name"] == "浓缩雾云" for x in ns["inventory"])
    assert next(x for x in ns["inventory"] if x["name"] == "铜币")["quantity"] == 2
    assert ns["skills"][0]["proficiency"] == 15 and ns["skills"][0]["realm"] == "略有小成"
    assert "肋侧微挫" in ns["status_tags"]
    # profile lock protects role, allows micro_status update
    zhou = next(n for n in nn if n["name"] == "老周")
    assert zhou["role"] == "掌柜" and zhou["micro_status"] == "脸色大变"
    # full lock protects everything
    heidao = next(n for n in nn if n["name"] == "黑刀")
    assert heidao["micro_status"] == "按刀"
    assert nc[0]["filled"] == 2
    assert len(deltas) >= 5


def test_d100_check_and_split_options():
    chk = resolve_d100_check(action="撬机", attr_name="灵巧", attr_value=4, skill_name="维修", skill_bonus=5, talent_name="稳手", talent_bonus=10, dc=50)
    assert chk["talent_bonus"] == 10
    assert chk["total"] == chk["die"] + 20 + 5 + 10
    nar, opts = split_narrative_and_options("雨落下来。\n\n选项：\n1 拔出扳手\n2 询问老周\n3 转身离开")
    assert nar == "雨落下来。"
    assert opts == ["拔出扳手", "询问老周", "转身离开"]
    # Fallback when writer omits 选项： header completely
    nar2, opts2 = split_narrative_and_options("废土风沙呼啸，眼前只剩半截铁门。", ["强行撬开铁门", "绕到侧翼侦查", "喊话试探里面"])
    assert nar2 == "废土风沙呼啸，眼前只剩半截铁门。"
    assert opts2 == ["强行撬开铁门", "绕到侧翼侦查", "喊话试探里面"]
    # Final safety net when both prose and fallback are missing
    _, opts3 = split_narrative_and_options("纯叙事无选项文本")
    assert len(opts3) >= 3


def test_health_and_session_lifecycle(tmp_path: Path):
    os.environ["WUJI_V2_DATA_DIR"] = str(tmp_path)
    with TestClient(app) as client:
        h = client.get("/api/v2/health")
        assert h.status_code == 200
        assert h.json()["research_works"] >= 550
        w = client.get("/api/v2/worlds")
        assert w.status_code == 200 and len(w.json()) == 10
        rs = client.get("/api/v2/rulesets")
        assert rs.status_code == 200
        rdata = rs.json()
        assert len(rdata["rulesets"]) == 9
        assert rdata["srd"]["counts"]["spells"] >= 50
        assert rdata["srd"]["counts"]["weapons"] >= 30
        assert len(rdata["elemental_combos"]) >= 5


def test_multi_system_trpg_dice_engine():
    from app.engine.rulesets import resolve_check_by_ruleset, resolve_san_check

    r5e = resolve_check_by_ruleset(ruleset_id="dnd5e", action="撬锁", attr_name="灵巧", attr_value=4, dc=15, advantage="advantage")
    assert r5e["ruleset"] == "dnd5e" and len(r5e["rolls"]) == 2 and r5e["die"] == max(r5e["rolls"])

    rcoc = resolve_check_by_ruleset(ruleset_id="coc7e", action="侦查", attr_name="感知", attr_value=4, advantage="advantage")
    assert rcoc["ruleset"] == "coc7e" and len(rcoc["rolls"]) == 2 and rcoc["die"] == min(rcoc["rolls"])

    rpf = resolve_check_by_ruleset(ruleset_id="pf2e", action="威吓", attr_name="魅力", attr_value=3, dc=16)
    assert rpf["ruleset"] == "pf2e" and rpf["outcome"] in ("大成功", "成功", "失败", "大失败")

    rpbta = resolve_check_by_ruleset(ruleset_id="pbta", action="强行突围", attr_name="体魄", attr_value=3)
    assert rpbta["ruleset"] == "pbta" and len(rpbta["rolls"]) == 2

    rfate = resolve_check_by_ruleset(ruleset_id="fate", action="制造优势", attr_name="智识", attr_value=3)
    assert rfate["ruleset"] == "fate" and len(rfate["rolls"]) == 4

    rwod = resolve_check_by_ruleset(ruleset_id="wod", action="压制心魔", attr_name="意志", attr_value=4, hunger=2)
    assert rwod["ruleset"] == "wod" and len(rwod["hunger_rolls"]) == 2

    rcp = resolve_check_by_ruleset(ruleset_id="cyberpunk", action="黑入终端", attr_name="智识", attr_value=4)
    assert rcp["ruleset"] == "cyberpunk" and len(rcp["rolls"]) >= 1

    san = resolve_san_check(65, 1, 6)
    assert san["san_after"] == 65 - san["loss"]


def test_world_agnostic_crpg_logic_engines():
    from app.engine.rulesets import evaluate_status_modifiers, resolve_death_save, resolve_surface_combo

    # Conditions -> net advantage / disadvantage & DoT
    m1 = evaluate_status_modifiers(["中毒", "燃烧"])
    assert m1["net_advantage"] == "disadvantage" and len(m1["dot_ticks"]) == 1
    m2 = evaluate_status_modifiers(["隐匿", "中毒"])  # 1-to-1 cancel!
    assert m2["net_advantage"] == "normal"

    # Surface combo engine
    c = resolve_surface_combo(["锈蚀掩体", "地面漏油"], "我掏出打火机点燃漏油逼退敌人")
    assert c is not None and c["enemy_dmg"] == 6 and c["enemy_condition"] == "燃烧"

    # Death Save state machine
    ds = resolve_death_save({"active": True, "successes": 2, "failures": 0})
    assert "death_saves" in ds and ds["die"] in range(1, 21)

    # D&D 5e Concentration Check & CoC 7e Skill Growth
    from app.engine.rulesets import resolve_coc_skill_growth, resolve_concentration_check

    conc = resolve_concentration_check(con_value=4, damage_taken=24)
    assert conc["dc"] == 12 and isinstance(conc["maintained"], bool)

    skills = [{"name": "侦查", "proficiency": 20, "improve_tick": True}]
    imps = resolve_coc_skill_growth(skills)
    assert len(imps) == 1 and skills[0]["improve_tick"] is False


def test_phase1_crpg_systems_and_payoff():
    from app.engine.crpg_systems import (
        attach_opposed_npc_roll,
        build_payoff_directive,
        compute_equipment_bonuses,
        evaluate_world_environment_rules,
        format_novel_markdown,
        parse_option_check_intent,
    )

    # 1. Equipment bonuses & armor
    eq = compute_equipment_bonuses([
        {"name": "锈蚀长刀", "category": "武器", "equipped": True},
        {"name": "废土防弹外套", "category": "护甲", "equipped": True},
        {"name": "未穿戴手枪", "category": "武器", "equipped": False},
    ])
    assert eq["check_bonus"] >= 6 and eq["armor"] >= 2 and len(eq["traits"]) >= 2

    # 2. Weather & time hard rules
    env = evaluate_world_environment_rules({"day": 1, "period": "深夜", "weather": "雷暴"}, "我悄悄潜行绕到敌人背后")
    assert "积水潮湿" in env["auto_surfaces"] and env["net_advantage"] == "advantage"

    # 3. Option hard-binding + Opposed NPC check
    opt = parse_option_check_intent("[话术 DC65] 逼问老周滤芯去向", {"体魄": 3, "魅力": 4}, [{"name": "老周", "attitude": -2}])
    assert opt is not None and opt["attr"] == "魅力" and opt["dc"] == 65 and opt["opposed_npc"]["name"] == "老周"
    opp = attach_opposed_npc_roll({"action": "话术检定", "total": 92, "dc": 65, "die": 72, "outcome": "成功", "success": True}, opt["opposed_npc"], "wuji_hybrid")
    assert "opposed" in opp and opp["opposed"]["npc_name"] == "老周"

    # 4. Payoff directive on crushing win
    payoff = build_payoff_directive(check={"outcome": "大成功", "opposed": {"crushing": True}}, equip_info=eq, surface_combo=None, encounter_zone="高地")
    assert "网文高光爽点" in payoff and "高地" in payoff

    # 5. Novel Markdown exporter
    md = format_novel_markdown({"title": "废土物语", "world_name": "末日废土", "state": {"name": "林砚", "identity": "拾荒者"}, "turns": [{"turn_no": 0, "narrative": "风沙呼啸。"}]})
    assert "# 废土物语" in md and "第 1 幕" in md

    # 6. Phase 2 Companion Hydration & Currency detection
    from app.engine.phase2_systems import detect_currency_key, ensure_companion_card

    comp = ensure_companion_card({"name": "老周", "role": "机械技师", "attitude": 2, "micro_status": "擦扳手"})
    assert comp["specialty"] == "智识" and comp["hp"] == 18
    assert detect_currency_key({"resources": {"生命": 20, "瓶盖": 35}}) == "瓶盖"

    # 7. Phase 3 Loot, Travel Event & Campaign Module Pack
    from app.engine.phase3_systems import build_campaign_module, generate_combat_loot, roll_travel_event

    loot = generate_combat_loot({"level": 2, "resources": {"生命": 20, "信用点": 50}}, "巷口伏击", ["拾荒者"])
    assert loot["currency_key"] == "信用点" and loot["xp_gain"] >= 30 and len(loot["items"]) == 1
    tr = roll_travel_event({"name": "辐射区", "danger": "危险"}, {"period": "深夜"})
    assert tr["kind"] in ("ambush", "discovery", "merchant", "smooth")
    mod = build_campaign_module({"title": "测试模组", "world_id": "apocalypse", "world_name": "末日废土", "state": {"name": "林砚"}})
    assert mod["format"] == "wuji_campaign_module_v2" and mod["starting_state"]["name"] == "林砚"

    # 8. Living World Autonomous Pulse, NPC Offscreen Lives, Overt/Covert Threads & Delayed Ripples
    from app.engine.world_sim import apply_world_pulse, pop_due_consequences

    st = {"map_nodes": [{"name": "外城渡口", "danger": "警戒"}], "world_time": {"day": 1, "period": "黄昏", "weather": "阴云"}}
    wd = apply_world_pulse(st, {
        "news": {"headline": "林砚单枪匹马击溃黑水帮", "detail": "外城传遍了你的名号", "caused_by_player": True},
        "world_event": {"title": "酸雨季逼近", "stage": "乌云压城", "progress_delta": 1, "max_stage": 5, "impact": "补给紧俏"},
        "npc_moves": [
            {"name": "老周", "location": "地下黑市", "goal": "倒卖净水滤芯", "offscreen_action": "正与神秘买家秘密接洽"},
            {"name": "全锁人", "location": "别处", "goal": "无", "offscreen_action": "不应被改"},
        ],
        "plot_thread": {"kind": "暗线", "title": "黑水帮的复仇密谋", "progress_delta": 1, "max_progress": 5, "next_beat": "悬赏令已发出", "secret_note": "雇佣了赏金猎人"},
        "delayed_ripple": {"cause": "放走了斥候", "effect": "斥候带援军在巷口埋伏", "delay_turns": 2},
        "price_multiplier": 1.3,
        "node_shift": {"name": "外城渡口", "danger": "危险"},
        "weather": "酸雨",
        "epithet": "废土孤狼",
    }, turn_no=3, locked_npc_names={"全锁人"})
    assert st["world_epithet"] == "废土孤狼" and st["map_nodes"][0]["danger"] == "危险" and st["world_time"]["weather"] == "酸雨"
    assert st["world_economy"]["price_multiplier"] == 1.3
    assert len(st["npc_lives"]) == 1 and st["npc_lives"][0]["name"] == "老周"
    assert st["plot_threads"][0]["kind"] == "暗线"
    assert len(pop_due_consequences(st, turn_no=4)) == 0
    due = pop_due_consequences(st, turn_no=5)
    assert len(due) == 1 and "埋伏" in due[0]["effect"]
    assert any("蝴蝶效应" in d for d in wd)


def test_universal_world_engine_cozy_and_hardcore():
    from app.world_engine.lexicon import resolve_world_lexicon
    from app.world_engine.state_machines import check_due_calendar_events, ensure_universal_world_state, propagate_social_ripple

    # Persisted script-generated semantic skin vs fallback
    custom_lex = resolve_world_lexicon({"lexicon": {"fame_label": "国民人气", "attention_label": "热搜关注度", "haven_label": "个人工作室"}})
    assert custom_lex["fame_label"] == "国民人气" and custom_lex["haven_label"] == "个人工作室"
    cozy_lex = resolve_world_lexicon({"world_name": "海边治愈咖啡馆", "selected_tags": ["温馨", "种田"]})
    assert cozy_lex["theme_kind"] == "cozy" and cozy_lex["fame_label"] == "人气" and "小店" in cozy_lex["haven_label"]

    # Social Graph ripple propagation (helping A boosts friend B, upsets rival C!)
    st = ensure_universal_world_state({
        "world_time": {"day": 3},
        "npc_relations": [{"a": "林小满", "b": "苏暖", "kind": "闺蜜"}, {"a": "林小满", "b": "陆沉", "kind": "死对头"}],
        "world_calendar": [{"id": "c1", "title": "海边烟火大会", "trigger_day": 3, "status": "upcoming"}],
    })
    npcs = [
        {"name": "林小满", "attitude": 2, "lock_level": "none"},
        {"name": "苏暖", "attitude": 0, "lock_level": "none"},
        {"name": "陆沉", "attitude": 0, "lock_level": "none"},
    ]
    rip = propagate_social_ripple(state=st, npcs=npcs, target_npc_name="林小满", attitude_delta=1)
    assert next(n for n in npcs if n["name"] == "苏暖")["attitude"] == 1
    assert next(n for n in npcs if n["name"] == "陆沉")["attitude"] == -1
    assert len(rip) == 2

    # Calendar day trigger
    due_cal = check_due_calendar_events(st)
    assert len(due_cal) == 1 and due_cal[0]["status"] == "active"


def test_access_password_lock():
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app

    orig = settings.wuji_access_password
    try:
        settings.wuji_access_password = "secret-cloud-pass"
        client = TestClient(app)

        # Health & auth status are public
        assert client.get("/api/v2/health").status_code == 200
        st = client.get("/api/v2/auth/status").json()
        assert st["auth_required"] is True and st["authenticated"] is False

        # Protected routes rejected without password
        assert client.get("/api/v2/sessions").status_code == 401

        # Wrong password rejected
        assert client.post("/api/v2/auth/login", json={"password": "wrong"}).status_code == 401

        # Correct password sets cookie & returns token
        ok = client.post("/api/v2/auth/login", json={"password": "secret-cloud-pass"})
        assert ok.status_code == 200 and ok.json()["ok"] is True
        assert client.get("/api/v2/sessions").status_code == 200

        # Logout clears cookie
        assert client.post("/api/v2/auth/logout").status_code == 200
        assert client.get("/api/v2/sessions").status_code == 401
    finally:
        settings.wuji_access_password = orig


def test_style_corpus_matcher_and_api():
    from app.engine.style_library import list_all_styles, pick_style_exemplar

    items = list_all_styles()
    assert len(items) >= 10

    # Turn 0 trans should pick the isekai arrival prologue exemplar
    ex0 = pick_style_exemplar(
        style="lightnovel",
        intent={"entry_mode": "trans", "world_name": "剑与魔法异世界", "selected_tags": ["轻小说", "异世界"]},
        event={"emotional_beat": "穿越落地"},
        turn_no=0,
    )
    assert ex0 is not None and ex0["id"] == "ln_isekai_prologue"

    # Comedy tags on daily turn should pick comedy banter
    ex1 = pick_style_exemplar(
        style="lightnovel",
        intent={"entry_mode": "trans", "world_name": "异世界", "selected_tags": ["沙雕", "搞笑"]},
        event={"emotional_beat": "推进"},
        turn_no=2,
    )
    assert ex1 is not None and ex1["id"] == "ln_comedy_banter"


def test_world_adaptive_story_fsm():
    from app.engine.story_fsm import apply_fsm_post_turn, pre_turn_fsm

    # 1. Cyberpunk junkyard gacha fresh start -> adapts archetype=scifi, cheat=gacha, blocks NPC in SOLO_EXPLORE!
    intent = {
        "world_id": "cyber",
        "world_name": "赛博近未来",
        "custom_brief": "得到抽卡系统后从垃圾场苏醒",
        "entry_mode": "trans",
        "start_mode": "fresh",
        "isekai_trope": "",
        "selected_tags": ["赛博朋克", "抽卡扭蛋"],
    }
    state = {"resources": {"生命": 20, "信用点": 10}, "inventory": [], "skills": [], "talents": []}
    ctx0 = pre_turn_fsm(state=state, intent=intent, npcs=[], player_input="开始第一章", turn_no=0)
    assert ctx0["fsm"]["archetype"] == "scifi"
    assert ctx0["fsm"]["cheat_type"] == "gacha"
    assert ctx0["allow_new_npc"] is False

    # Turn 1: SOLO_EXPLORE still blocks unsolicited NPC, explicit gacha pull guarantees real cyberware reward!
    ctx1 = pre_turn_fsm(state=state, intent=intent, npcs=[], player_input="先试试首次免费抽卡！", turn_no=1)
    assert ctx1["phase"] == "SOLO_EXPLORE" and ctx1["allow_new_npc"] is False
    assert ctx1["forced_reward"] is not None and ctx1["forced_reward"]["kind"] == "gacha_pull"
    deltas = []
    apply_fsm_post_turn(state=state, intent=intent, muts={}, fsm_ctx=ctx1, deltas=deltas, turn_no=1)
    assert len(state["inventory"]) == 1 and state["resources"]["信用点"] > 10

    # Turn 2: Player says "不管了" -> PivotBreakerFSM physically cuts old turns, still in solo protection!
    ctx2 = pre_turn_fsm(state=state, intent=intent, npcs=[], player_input="不管了，换地方继续翻垃圾", turn_no=2)
    assert ctx2["pivot_triggered"] is True and ctx2["cut_before_turn"] == 2
    assert ctx2["phase"] == "SOLO_EXPLORE" and ctx2["allow_new_npc"] is False

    # Turn 3: After 2 solo exploration turns, unlocks FIRST_CONTACT organically!
    ctx3 = pre_turn_fsm(state=state, intent=intent, npcs=[], player_input="往远处亮灯的据点走去", turn_no=3)
    assert ctx3["phase"] == "FIRST_CONTACT" and ctx3["allow_new_npc"] is True

    # 2. Hardcore CoC/Horror campaign -> pity_threshold=0, NEVER drops shiny loot!
    grim_intent = {"world_id": "horror", "world_name": "克苏鲁诡秘", "ruleset_id": "coc7e", "selected_tags": ["克苏鲁", "黑色悬疑"]}
    grim_state = {"resources": {"生命": 12, "理智": 60}, "inventory": [], "skills": [], "talents": []}
    g0 = pre_turn_fsm(state=grim_state, intent=grim_intent, npcs=[], player_input="开始", turn_no=0)
    assert g0["fsm"]["profile_id"] == "hardcore_grim" and g0["fsm"]["pity_threshold"] == 0
    grim_state["story_fsm"]["turns_since_reward"] = 10
    g5 = pre_turn_fsm(state=grim_state, intent=grim_intent, npcs=[], player_input="在雨夜里调查旧教堂", turn_no=5)
    assert g5["forced_reward"] is None


def test_v1_assets_phase1_bridge_and_writer_fix():
    from app.engine.v1_assets import get_world_expansion, get_world_state_schema, sample_orthogonal_recipe
    from app.engine.writer import build_writer_messages

    # 1. World-native STATE_SCHEMAS
    wx = get_world_state_schema("wuxia")
    assert wx["attrs"] == ["膂力", "悟性", "福缘", "魅力"] and "内力" in wx["res"]
    coc = get_world_state_schema("horror")
    assert "理智" in coc["res"]

    # 2. 9-axis orthogonal recipe across ALL 551 works (including manga_form!)
    rec = sample_orthogonal_recipe(world_id="fantasy", seed_text="test-seed", user_structure={"growth_mode": "凡人流"}, tone="欢乐搞笑")
    assert rec.get("成长方式") == "凡人流"
    assert "叙事形式" in rec and len(rec) >= 6

    # 3. 1.0 World identity expansion
    exp = get_world_expansion("cyber")
    assert "赛博身份扩展" in exp

    # 4. Writer dead-var bug fixed: STYLE_GUIDES, world_naming, rating, and NPC_KNOWLEDGE_RULE are all injected!
    msgs = build_writer_messages(
        intent={"world_id": "fantasy", "world_name": "剑与魔法", "rating": "成熟向", "recipe": rec},
        state={"name": "艾伦", "identity": "新人", "location": "王都", "inventory": [], "skills": []},
        npcs=[],
        event={"event_summary": "测试事件", "world_reactions": "测试反应"},
        recent_history=[],
        player_input="环顾四周",
        style="lightnovel",
        turn_no=1,
    )
    sys_p = msgs[0]["content"]
    assert "轻小说" in sys_p and "叙事尺度：成熟向" in sys_p and "NPC信息隔离铁律" in sys_p and "命名规矩" in sys_p


def test_phase2_potential_tension_genette_and_jaccard():
    from app.engine.story_fsm import apply_fsm_post_turn, bigram_jaccard, infer_genette_duration, pre_turn_fsm

    # 1. Genette 3-tier duration
    assert infer_genette_duration("我决定直接快进睡到天亮", False) == "ellipsis"
    assert infer_genette_duration("一路赶路去铁锈镇", False) == "summary"
    assert infer_genette_duration("拔剑迎击冲过来的野猪王", True) == "scene"

    # 2. 1.0 Character-bigram Jaccard anti-repeat (>= 0.45 triggers repeat_streak)
    assert bigram_jaccard("在垃圾堆里撬开废铁壳发现三号仓标签", "继续在垃圾堆里撬开废铁壳看到三号仓标签") >= 0.45
    assert bigram_jaccard("在垃圾堆里撬开废铁壳", "走进王都酒馆点了一杯麦酒") < 0.2

    # 3. Steady growth (我吃西红柿式) accumulates Potential P(t) smoothly before releasing into Sequel!
    intent = {"world_id": "xianxia", "world_name": "仙侠修真", "selected_tags": ["稳健发育", "凡人稳步积累"]}
    st = {"resources": {"气血": 20, "灵石": 15}, "inventory": [], "skills": [], "talents": []}
    pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="开始", turn_no=0)
    # Turn 1 cultivation builds P(t) without forcing premature drop (threshold 0.78)
    c1 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="打坐修炼吐纳灵气", turn_no=1)
    assert c1["forced_reward"] is None and c1["potential"] > 0.3
    apply_fsm_post_turn(state=st, intent=intent, muts={}, fsm_ctx=c1, deltas=[], turn_no=1, event_summary="在静室打坐吐纳灵气稳固基础")
    # Repeating the exact same event summary increments repeat_streak!
    apply_fsm_post_turn(state=st, intent=intent, muts={}, fsm_ctx=c1, deltas=[], turn_no=2, event_summary="继续在静室打坐吐纳灵气稳固基础")
    assert st["story_fsm"]["repeat_streak"] >= 1


def test_phase3_naming_spoken_and_commitments():
    from app.engine.naming import classify_spoken, derived_name_table, pick_name
    from app.engine.story_fsm import pre_turn_fsm

    # 1. Verbalized Sampling picks lowest-prob non-cliche in [0.05, 0.40]
    picked = pick_name([
        {"name": "青石镇", "probability": 0.40},
        {"name": "灰盐渡", "probability": 0.12},
        {"name": "风车镇", "probability": 0.25},
        {"name": "怪异乱码地", "probability": 0.01},
    ])
    assert picked == "灰盐渡"

    # 2. Zero-cost derived name table
    nt = derived_name_table({"location": "灰盐渡", "map_nodes": [{"name": "铁锚码头"}]}, [{"name": "老周"}])
    assert "灰盐渡" in nt and "老周" in nt

    # 3. Spoken vs unspoken inner thought isolation + hard refusal commitment
    assert classify_spoken("（心里想：这家伙绝对在吹牛）") is False
    assert classify_spoken("我暗自盘算着怎么溜走") is False
    assert classify_spoken("我笑着问道：“老板，这把剑怎么卖？”") is True

    st = {"resources": {"生命": 20, "金币": 20}, "inventory": [], "skills": [], "talents": []}
    intent = {"world_id": "fantasy", "world_name": "剑与魔法", "start_mode": "fresh"}
    pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="开始", turn_no=0)
    c1 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="心里嘀咕着：拒绝这个奇怪的委托，我没兴趣", turn_no=1)
    assert c1["spoken"] is False
    assert "心理活动隔离" in c1["writer_directive"]
    assert "玩家硬拒绝契约" in c1["adjudicator_directive"]
    assert any(cm["kind"] == "refusal" for cm in st["story_fsm"]["commitments"])


def test_migration_fsm_real_world_to_landing():
    from app.engine.migration_fsm import default_origin_location
    from app.engine.story_fsm import pre_turn_fsm

    intent = {
        "world_id": "xianxia",
        "world_name": "修仙问道",
        "entry_mode": "trans",
        "start_mode": "fresh",
        "isekai_trope": "underworld",
        "crossing_mode": "detailed",
        "pace": "medium",
        "target_location": "大夏安澶郡·纪氏山庄",
    }
    st = {
        "location": default_origin_location("underworld", "trans"),
        "resources": {"气血": 20, "灵石": 15},
        "inventory": [],
        "skills": [],
        "talents": [],
    }

    # Turn 0: starts in real modern world (phase 0 ORIGIN_LIFE)
    c0 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="开始", turn_no=0)
    assert c0["migration"]["active"] is True and c0["migration"]["phase"] == 0
    assert "现实世界" in st["location"] and "现实世界" in c0["writer_directive"]

    # Turn 1 -> APPROACH (phase 1), Turn 2 -> THRESHOLD (phase 2), Turn 3 -> IN_TRANSIT (phase 3 地府轮回)
    c1 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="沿着雨夜街角往前走", turn_no=1)
    assert c1["migration"]["phase"] == 1 and c1["forced_reward"] is None
    c2 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="冲上去推开路边的女孩", turn_no=2)
    assert c2["migration"]["phase"] == 2
    c3 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="走进大殿看女娲图", turn_no=3)
    assert c3["migration"]["phase"] == 3 and "地府轮回" in c3["writer_directive"]
    assert "hint" in c3["migration"]["dm_actions"] and "temporer" in c3["migration"]["dm_actions"]

    # Turn 4 -> FIRST_LANDING (phase 4): location snaps cleanly to target world!
    c4 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="趁乱避开孟婆汤投胎", turn_no=4)
    assert c4["migration"]["phase"] == 4 and c4["migration"]["just_landed"] is True
    assert st["location"] == "大夏安澶郡·纪氏山庄"

    # Turn 5 -> ARRIVED (re-enabler lifts all migration locks & hands off to main loop!)
    c5 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="打量四周新环境", turn_no=5)
    assert c5["migration"]["active"] is False and c5["phase"] in ("SOLO_EXPLORE", "FIRST_CONTACT")


def test_webnovel_blueprints_4stage_loop():
    from app.engine.story_fsm import pre_turn_fsm
    from app.engine.webnovel_blueprints import (
        create_custom_blueprint,
        delete_custom_blueprint,
        ensure_blueprints_seeded,
        list_blueprints_summary,
        match_blueprint,
    )

    ensure_blueprints_seeded(force=True)
    bps = list_blueprints_summary()
    assert len(bps) >= 20
    # Verify 551-work cross-indexing populated linked_works in SQLite!
    assert sum(b.get("linked_works_count", 0) for b in bps) >= 30

    # Filter & search in SQLite
    mystic_bps = list_blueprints_summary(q="诡秘")
    assert any(b["id"] == "mystic_persona" for b in mystic_bps)

    # Custom blueprint CRUD persisted in SQLite
    custom = create_custom_blueprint(
        name="克苏鲁锦衣卫查案流",
        category="悬疑诡秘",
        references=["诡秘之主", "大奉打更人"],
        match_tags=["民俗志怪", "悬疑紧张"],
        buildup="暗查京城诡案收集密卷",
        obstacle="朝堂权贵与不可名状邪祟夹击",
        payoff="亮出密档与绣春刀绝杀破局",
        upgrade="升任千户解锁深宫秘辛",
    )
    assert custom["id"].startswith("custom_") and custom["builtin"] is False
    assert delete_custom_blueprint(custom["id"]) is True

    # Auto-match classic works
    assert match_blueprint({"world_id": "mystery", "selected_tags": ["诡秘", "马甲身份"]})["id"] == "mystic_persona"
    assert match_blueprint({"world_id": "cyber", "entry_mode": "game"})["id"] == "mechanic_fourth_calamity"
    assert match_blueprint({"world_id": "xianxia", "selected_tags": ["凡人流", "稳健发育"]})["id"] == "mortal_cultivation"
    assert match_blueprint({"world_id": "fantasy", "selected_tags": ["迪化流", "误解喜剧"]})["id"] == "deification_misunderstanding"
    assert match_blueprint({"world_id": "fantasy", "selected_tags": ["恶役令嬢", "破灭Flag回避"]})["id"] == "villainess_flag_avoid"
    assert match_blueprint({"world_id": "mystery", "selected_tags": ["无限流", "倒计时"]})["id"] == "infinite_instance"

    # Full 4-stage loop: buildup -> obstacle -> payoff -> upgrade -> cycle 2 buildup
    intent = {
        "world_id": "cyber",
        "world_name": "星海机械纪元",
        "entry_mode": "native",
        "blueprint_id": "mechanic_fourth_calamity",
    }
    st = {"resources": {"生命": 20, "信用点": 50}, "inventory": [], "skills": [], "talents": []}
    c0 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="开始", turn_no=0, pacing_speed="fast")
    assert c0["arc_loop"]["stage"] == "buildup" and "超神机械师" in c0["adjudicator_directive"]

    c1 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="调查敌方据点遭遇围攻冲突", turn_no=1, pacing_speed="fast")
    assert c1["arc_loop"]["stage"] == "obstacle"

    c2 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="启动机甲爆兵反击碾压", turn_no=2, pacing_speed="fast")
    assert c2["arc_loop"]["stage"] == "payoff"

    c3 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="清点战利品升级基地", turn_no=3, pacing_speed="fast")
    assert c3["arc_loop"]["stage"] == "upgrade"

    c4 = pre_turn_fsm(state=st, intent=intent, npcs=[], player_input="出发前往星际新舞台", turn_no=4, pacing_speed="fast")
    assert c4["arc_loop"]["stage"] == "buildup" and c4["arc_loop"]["cycle"] == 2


def test_teardown_corpus_blueprints_and_beats():
    from app.engine.webnovel_blueprints import (
        corpus_beat,
        corpus_works,
        ensure_blueprints_seeded,
        get_blueprint,
        load_teardowns,
        load_trope_atoms,
        opening_golden_chapters_hint,
        step_arc_loop,
        villain_tier_for,
    )

    tds = load_teardowns()
    assert len(tds) >= 250
    assert any(w["title"] == "凡人修仙传" for w in tds.values())
    assert any("無職転生" in w["title"] for w in tds.values())
    assert {a["kind"] for a in load_trope_atoms()} >= {"golden_finger", "opening_hook", "shuang", "obstacle"}

    ensure_blueprints_seeded(force=True)
    bp = get_blueprint("c_xianxia_artifact")
    assert bp and "凡人修仙传" in bp["corpus"]["source_titles"]
    assert corpus_works(bp)
    # Hand-written legacy blueprints are now linked to real teardowns too
    assert get_blueprint("mystic_persona")["corpus"].get("source_titles")

    # Villain ladder escalates within a volume; final boss only from volume 4
    assert villain_tier_for(1)[1] == "炮灰"
    assert villain_tier_for(3)[1] == "卷Boss"
    assert villain_tier_for(12)[1] == "幕后终极"

    beat = corpus_beat(bp, stage="payoff", cycle=1, turn_no=3)
    assert beat["source_work"] and "严禁照搬" in beat["adjudicator"]
    assert beat["chapter_hook"] and "章末钩子" in beat["writer"]
    assert "黄金三章" in opening_golden_chapters_hint(bp)

    arc = {"blueprint_id": "c_xianxia_artifact", "stage": "obstacle", "cycle": 1, "turns_in_stage": 0}
    ctx = step_arc_loop(arc=arc, intent={}, state={}, player_input="底牌反击", turn_no=2,
                        potential=0.7, has_encounter=False, forced_reward=False)
    assert ctx["stage"] == "payoff" and ctx["volume"] == 1
    assert "拆书参照" in ctx["adjudicator_note"]

    client = TestClient(app)
    detail = client.get("/api/v2/blueprints/c_xianxia_artifact").json()
    assert detail["source_works"] and detail["source_works"][0]["volumes"]
    assert client.get("/api/v2/trope-atoms?kind=shuang").json()
    assert len(client.get("/api/v2/blueprints").json()) >= 75
