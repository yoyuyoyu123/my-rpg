"""Layer 2: Event Layer — GM Adjudicator + Programmatic Rule Verification & Ledger Settlement.

Key 2.0 principle:
- Separates Event Decisions from Prose Rendering.
- Enforces strict world/inventory boundaries in `action` mode (no hallucinated items!).
- Allows controlled directorial nudges & schema evolution in `intent` mode (`🔮 意念`).
- Computes real d100 risk checks (including attribute*5 + skill + talent +10) programmatically.
"""
from __future__ import annotations

import json
import re
import secrets
from typing import Any

from app.engine.crpg_systems import (
    attach_opposed_npc_roll,
    compute_equipment_bonuses,
    evaluate_world_environment_rules,
    parse_option_check_intent,
)
from app.engine.phase3_systems import generate_combat_loot
from app.engine.rulesets import (
    evaluate_status_modifiers,
    get_ruleset,
    resolve_check_by_ruleset,
    resolve_concentration_check,
    resolve_surface_combo,
    roll_passive_check,
)
from app.llm import llm_client
from app.world_engine.state_machines import check_due_calendar_events, propagate_social_ripple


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


def resolve_d100_check(
    *,
    action: str,
    attr_name: str,
    attr_value: int,
    skill_name: str = "",
    skill_bonus: int = 0,
    talent_name: str = "",
    talent_bonus: int = 0,
    dc: int = 55,
) -> dict[str, Any]:
    die = secrets.randbelow(100) + 1
    dc_clamped = max(35, min(90, int(dc)))
    total = die + max(0, min(20, int(attr_value))) * 5 + skill_bonus + talent_bonus
    if total - dc_clamped >= 30:
        outcome = "大成功"
    elif total >= dc_clamped:
        outcome = "成功"
    elif dc_clamped - total >= 30:
        outcome = "大失败"
    else:
        outcome = "失败"
    return {
        "action": action[:24],
        "attr": attr_name,
        "attr_value": attr_value,
        "skill": skill_name,
        "skill_bonus": skill_bonus,
        "talent": talent_name,
        "talent_bonus": talent_bonus,
        "die": die,
        "total": total,
        "dc": dc_clamped,
        "outcome": outcome,
        "success": outcome in ("成功", "大成功"),
    }


def apply_event_mutations(
    state: dict[str, Any],
    npcs: list[dict[str, Any]],
    clocks: list[dict[str, Any]],
    mutations: dict[str, Any],
    turn_no: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Authoritative programmatic settlement — returns updated (state, npcs, clocks, deltas)."""
    s = json.loads(json.dumps(state))
    npc_list = json.loads(json.dumps(npcs))
    clock_list = json.loads(json.dumps(clocks))
    deltas: list[str] = []

    if not isinstance(mutations, dict):
        return s, npc_list, clock_list, deltas

    # 1. Location
    new_loc = str(mutations.get("location") or "").strip()[:60]
    if new_loc and new_loc != s.get("location"):
        s["location"] = new_loc
        deltas.append(f"📍 {new_loc}")

    # 2. Resources (HP, energy, currency, etc.) + Programmatic Equipped Armor Damage Reduction
    res = s.setdefault("resources", {})
    caps = s.get("resource_caps") or {}
    hp_key = next((k for k in ("生命", "气血", "HP") if k in res), None)
    hp_before = int(res[hp_key]) if hp_key else 0
    equip_now = compute_equipment_bonuses(s.get("inventory") or [])
    for k, dv in (mutations.get("resource_delta") or {}).items():
        if k not in res:
            continue
        try:
            delta = int(dv)
        except (TypeError, ValueError):
            continue
        if delta == 0:
            continue
        if k == hp_key and delta < 0 and equip_now["armor"] > 0:
            mitigated = min(abs(delta) - 1, equip_now["armor"]) if abs(delta) > 1 else 0
            if mitigated > 0:
                delta += mitigated
                deltas.append(f"🛡️ 护甲减伤 -{mitigated}")
        old_val = int(res[k])
        new_val = max(0, old_val + delta)
        if k in caps:
            new_val = min(int(caps[k]), new_val)
        res[k] = new_val
        sign = "+" if delta > 0 else ""
        deltas.append(f"◈ {k} {sign}{delta}")

    # 3. Inventory additions & deltas
    inv = s.setdefault("inventory", [])
    for item in (mutations.get("items_add") or []):
        if not isinstance(item, dict) or not item.get("name"):
            continue
        name = str(item["name"]).strip()[:40]
        qty = max(1, int(item.get("quantity") or 1))
        existing = next((x for x in inv if x.get("name") == name), None)
        if existing:
            existing["quantity"] = int(existing.get("quantity") or 1) + qty
        else:
            inv.append({
                "id": f"it_{len(inv) + 1}_{turn_no}",
                "name": name,
                "category": str(item.get("category") or "物品")[:16],
                "quantity": qty,
                "equipped": bool(item.get("equipped", False)),
                "description": str(item.get("description") or "")[:100],
            })
        deltas.append(f"🎒 +{name}" + (f"×{qty}" if qty > 1 else ""))

    for rem in (mutations.get("items_delta") or []):
        if not isinstance(rem, dict) or not rem.get("name"):
            continue
        name = str(rem["name"]).strip()
        try:
            delta = int(rem.get("delta") or 0)
        except (TypeError, ValueError):
            continue
        if delta == 0:
            continue
        existing = next((x for x in inv if x.get("name") == name), None)
        if existing:
            existing["quantity"] = int(existing.get("quantity") or 1) + delta
            if existing["quantity"] <= 0:
                inv.remove(existing)
            sign = "+" if delta > 0 else ""
            deltas.append(f"🎒 {name} {sign}{delta}")

    # 4. Skill progress
    skills = s.setdefault("skills", [])
    for sp in (mutations.get("skill_progress") or []):
        if not isinstance(sp, dict) or not sp.get("name"):
            continue
        name = str(sp["name"]).strip()
        delta = max(1, min(20, int(sp.get("delta") or 5)))
        sk = next((x for x in skills if x.get("name") == name), None)
        if sk:
            sk["proficiency"] = min(100, int(sk.get("proficiency") or 0) + delta)
            if sp.get("realm"):
                sk["realm"] = str(sp["realm"])[:16]
            deltas.append(f"✦ {name} +{delta}%")

    # 4b. New skills unlocked (from goddess negotiation, gacha, breakthroughs, etc.)
    for ns in (mutations.get("skills_add") or []):
        if isinstance(ns, str):
            ns = {"name": ns}
        if not isinstance(ns, dict) or not ns.get("name"):
            continue
        sname = str(ns["name"]).strip()[:32]
        if sname and not any(x.get("name") == sname for x in skills):
            skills.append({
                "name": sname,
                "category": str(ns.get("category") or "特长")[:16],
                "realm": str(ns.get("realm") or "入门")[:16],
                "proficiency": max(10, min(100, int(ns.get("proficiency") or 35))),
                "coefficient": float(ns.get("coefficient") or 2.0),
                "active": True,
                "description": str(ns.get("description") or "新习得的核心能力")[:100],
            })
            deltas.append(f"✦ 习得新技能：{sname}")

    # 5. Temporary status tags (like BladeRPG's 肋侧微挫 / 因果扰动)
    tags = s.setdefault("status_tags", [])
    for t in (mutations.get("status_add") or []):
        ts = str(t or "").strip()[:30]
        if ts and ts not in tags:
            tags.append(ts)
            deltas.append(f"⚡ {ts}")
    for t in (mutations.get("status_remove") or []):
        ts = str(t or "").strip()
        if ts in tags:
            tags.remove(ts)

    # 6. NPCs (respecting lock_level: full locks everything; profile locks role/speaking_style)
    for nu in (mutations.get("npcs_update") or []):
        if not isinstance(nu, dict) or not nu.get("name"):
            continue
        name = str(nu["name"]).strip()[:30]
        existing = next((n for n in npc_list if n.get("name") == name), None)
        if existing:
            lock = existing.get("lock_level", "none")
            if lock == "full":
                continue
            if nu.get("micro_status"):
                existing["micro_status"] = str(nu["micro_status"]).strip()[:20]
            if lock != "profile":
                if nu.get("role"):
                    existing["role"] = str(nu["role"]).strip()[:30]
                if nu.get("speaking_style"):
                    existing["speaking_style"] = str(nu["speaking_style"]).strip()[:40]
            if nu.get("attitude_delta"):
                att_d = max(-2, min(2, int(nu["attitude_delta"])))
                existing["attitude"] = int(existing.get("attitude") or 0) + att_d
                if att_d > 0:
                    deltas.append(f"▲ {name} 赞同了你 (+{att_d})")
                elif att_d < 0:
                    deltas.append(f"▼ {name} 不赞同你 ({att_d})")
                deltas.extend(propagate_social_ripple(state=s, npcs=npc_list, target_npc_name=name, attitude_delta=att_d))
            if nu.get("memoir_note"):
                existing["memoir"] = (str(existing.get("memoir") or "") + "；" + str(nu["memoir_note"])).strip("；")[-220:]
            existing["updated_turn"] = turn_no
        else:
            npc_list.append({
                "id": f"npc_{len(npc_list) + 1}_{turn_no}",
                "name": name,
                "role": str(nu.get("role") or "在场人物")[:30],
                "speaking_style": str(nu.get("speaking_style") or "")[:40],
                "micro_status": str(nu.get("micro_status") or "注视着局势")[:20],
                "attitude": max(-10, min(10, int(nu.get("attitude_delta") or 0))),
                "lock_level": "none",
                "knows": [],
                "memoir": str(nu.get("memoir_note") or "")[:200],
                "updated_turn": turn_no,
            })
            deltas.append(f"👤 登场：{name}")

    # 7. Clocks (Blades in the Dark progress clocks — fuzzy match + guaranteed tick + post-burst reset!)
    ticked_any = False
    for cu in (mutations.get("clock_ticks") or []):
        if not isinstance(cu, dict) or not cu.get("name"):
            continue
        cname = str(cu["name"]).strip()[:30]
        tick = max(1, min(3, int(cu.get("delta") or 1)))
        cl = next((c for c in clock_list if c.get("name") == cname), None)
        if not cl:
            cl = next((c for c in clock_list if cname in str(c.get("name", "")) or str(c.get("name", "")) in cname), None)
        if not cl and clock_list:
            cl = next((c for c in clock_list if int(c.get("filled") or 0) < int(c.get("size") or 6)), clock_list[0])
        if cl:
            cl["filled"] = min(int(cl.get("size") or 6), int(cl.get("filled") or 0) + tick)
            deltas.append(f"⏳ {cl['name']} {cl['filled']}/{cl['size']}")
            ticked_any = True
    # Reset clocks that were already full and just burst this turn, or auto-tick primary clock +1 so tension visibly climbs!
    if turn_no > 0 and clock_list:
        for cl in clock_list:
            if int(cl.get("filled") or 0) >= int(cl.get("size") or 6) and not ticked_any:
                cl["filled"] = 1
                deltas.append(f"🔥 局势爆发并进入新阶段：{cl['name']} 1/{cl['size']}")
                ticked_any = True
                break
        if not ticked_any:
            primary = next((c for c in clock_list if int(c.get("filled") or 0) < int(c.get("size") or 6)), None)
            if primary:
                primary["filled"] = min(int(primary.get("size") or 6), int(primary.get("filled") or 0) + 1)
                deltas.append(f"⏳ {primary['name']} {primary['filled']}/{primary['size']}")
    for nc in (mutations.get("clock_new") or [])[:1]:
        if isinstance(nc, dict) and nc.get("name"):
            cname = str(nc["name"]).strip()[:30]
            if not any(c.get("name") == cname for c in clock_list):
                clock_list.append({"name": cname, "size": max(3, min(8, int(nc.get("size") or 4))), "filled": 0})
                deltas.append(f"⏳ 新进度钟：{cname}")

    # 8. CRPG Map nodes discovery (throttled: max 1 genuine macro location per turn, reject micro-props!)
    map_nodes = s.setdefault("map_nodes", [])
    cur_loc = str(s.get("location") or "").strip()
    if cur_loc and not any(n.get("name") == cur_loc for n in map_nodes):
        prev_node = map_nodes[-1]["name"] if map_nodes else None
        map_nodes.append({
            "id": f"loc_{len(map_nodes) + 1}",
            "name": cur_loc,
            "desc": "当前所在区域",
            "danger": "警戒",
            "visited": True,
            "connected_to": [prev_node] if prev_node else [],
        })
        if prev_node:
            map_nodes[-2].setdefault("connected_to", []).append(cur_loc)
    discovered_this_turn = 0
    for mn in (mutations.get("map_discover") or []):
        if discovered_this_turn >= 1 or len(map_nodes) >= 12:
            break
        if not isinstance(mn, dict) or not mn.get("name"):
            continue
        mname = str(mn["name"]).strip()[:20]
        # Skip overly granular micro-spots (like "第三根系缆桩旁暗渠口")
        if len(mname) > 14 or any(w in mname for w in ("旁", "角", "缝", "桌上", "床下", "脚边")):
            continue
        if not any(n.get("name") == mname for n in map_nodes):
            danger = str(mn.get("danger") or "警戒")
            if danger not in ("安全", "警戒", "危险"):
                danger = "警戒"
            map_nodes.append({
                "id": f"loc_{len(map_nodes) + 1}",
                "name": mname,
                "desc": str(mn.get("desc") or "新发现区域")[:50],
                "danger": danger,
                "visited": mname == cur_loc,
                "connected_to": [cur_loc] if cur_loc else [],
            })
            cur_obj = next((n for n in map_nodes if n.get("name") == cur_loc), None)
            if cur_obj and mname not in (cur_obj.get("connected_to") or []):
                cur_obj.setdefault("connected_to", []).append(mname)
            deltas.append(f"🗺️ 新区域：{mname}")
            discovered_this_turn += 1
    for n in map_nodes:
        if n.get("name") == cur_loc:
            n["visited"] = True

    # 9. CRPG Quests (throttled: max 1 new quest per turn, keep active list focused <= 4)
    quests = s.setdefault("quests", [])
    active_q_count = sum(1 for q in quests if q.get("status") == "active")
    for qa in (mutations.get("quest_add") or [])[:1]:
        if active_q_count >= 4:
            break
        if isinstance(qa, dict) and qa.get("title"):
            qtitle = str(qa["title"]).strip()[:32]
            if not any(q.get("title") == qtitle for q in quests):
                quests.append({
                    "id": f"q_{len(quests) + 1}_{turn_no}",
                    "title": qtitle,
                    "kind": "主线" if qa.get("kind") == "主线" else "支线",
                    "status": "active",
                    "next_step": str(qa.get("next_step") or "")[:70],
                })
                deltas.append(f"◇ 新任务：{qtitle}")
                active_q_count += 1
    for qc in (mutations.get("quest_complete") or []):
        qtitle = str(qc or "").strip()
        for q in quests:
            if q.get("title") == qtitle and q.get("status") != "done":
                q["status"] = "done"
                deltas.append(f"✓ 任务完成：{qtitle}")
                mutations.setdefault("_auto_xp", 0)
                mutations["_auto_xp"] = int(mutations["_auto_xp"]) + 40
    for qf in (mutations.get("quest_fail") or []):
        qtitle = str(qf or "").strip()
        for q in quests:
            if q.get("title") == qtitle and q.get("status") == "active":
                q["status"] = "failed"
                deltas.append(f"✕ 任务失败：{qtitle}")
    for qs in (mutations.get("quest_stage") or []):
        if isinstance(qs, dict) and qs.get("title") and qs.get("stage"):
            for q in quests:
                if q.get("title") == str(qs["title"]).strip():
                    st_txt = str(qs["stage"]).strip()[:60]
                    q.setdefault("stages", []).append(st_txt)
                    if qs.get("next_step"):
                        q["next_step"] = str(qs["next_step"]).strip()[:80]
                    deltas.append(f"◇ 任务推进：{q['title']}")

    # 9b. Clue Board auto-discovery (throttled: max 1 decisive clue per turn)
    clues = s.setdefault("clues", [])
    for cl_in in (mutations.get("clues_add") or [])[:1]:
        if isinstance(cl_in, dict) and cl_in.get("title"):
            ctitle = str(cl_in["title"]).strip()[:36]
            if not any(c.get("title") == ctitle for c in clues):
                clues.append({
                    "id": f"cl_{len(clues) + 1}_{turn_no}",
                    "title": ctitle,
                    "detail": str(cl_in.get("detail") or "")[:120],
                    "turn_no": turn_no,
                })
                deltas.append(f"🔍 发现线索：{ctitle}")

    # 10. CRPG XP, Leveling, Stat Points & Perk Points
    s.setdefault("level", 1)
    s.setdefault("xp", 0)
    s.setdefault("stat_points", 0)
    s.setdefault("perk_points", 1)
    xp_gain = 0
    try:
        xp_gain = max(0, int(mutations.get("xp_gain") or 0)) + int(mutations.get("_auto_xp") or 0)
    except (TypeError, ValueError):
        xp_gain = 0
    if xp_gain > 0:
        s["xp"] = int(s.get("xp") or 0) + xp_gain
        deltas.append(f"★ 经验 +{xp_gain}")
        while s["xp"] >= int(s["level"]) * 100:
            s["xp"] -= int(s["level"]) * 100
            s["level"] = int(s["level"]) + 1
            s["stat_points"] = int(s.get("stat_points") or 0) + 1
            s["perk_points"] = int(s.get("perk_points") or 0) + 1
            deltas.append(f"🎉 升级 Lv.{s['level']}（+1属性点 +1专长点）")

    # 11. CRPG Factions / Reputation
    factions = s.setdefault("factions", [])
    for fd in (mutations.get("factions_delta") or []):
        if not isinstance(fd, dict) or not fd.get("name"):
            continue
        fname = str(fd["name"]).strip()[:28]
        try:
            dv = max(-25, min(25, int(fd.get("delta") or 0)))
        except (TypeError, ValueError):
            dv = 0
        existing_f = next((f for f in factions if f.get("name") == fname), None)
        if existing_f:
            existing_f["rep"] = max(-100, min(100, int(existing_f.get("rep") or 0) + dv))
            if fd.get("note"):
                existing_f["note"] = str(fd["note"])[:60]
        else:
            factions.append({
                "name": fname,
                "rep": max(-100, min(100, dv)),
                "note": str(fd.get("note") or "初次接触")[:60],
            })
        if dv != 0:
            sign = "+" if dv > 0 else ""
            deltas.append(f"🤝 {fname} 声望 {sign}{dv}")

    # 12. CRPG Tactical Encounter / Combat Tracker + Post-Combat Loot
    enc_mut = mutations.get("encounter")
    if isinstance(enc_mut, dict):
        if enc_mut.get("active") is False:
            prev_enc = s.get("encounter") or {}
            if prev_enc.get("active"):
                enemy_names = [e.get("name", "敌手") for e in (prev_enc.get("enemies") or [])]
                s["encounter"] = {"active": False, "name": "", "round": 0, "enemies": [], "environment": []}
                deltas.append("⚔️ 遭遇战结束")
                if mutations.get("_post_combat_loot", True):
                    s["loot_pending"] = generate_combat_loot(s, prev_enc.get("name") or "遭遇战", enemy_names)
                    deltas.append("🎁 战后战利品待拾取")
        elif enc_mut.get("active") is True:
            prev_enc = s.get("encounter") or {}
            enemies_clean = []
            for en in (enc_mut.get("enemies") or []):
                if isinstance(en, dict) and en.get("name"):
                    mhp = max(1, int(en.get("max_hp") or en.get("hp") or 12))
                    hp = max(0, min(mhp, int(en.get("hp") if en.get("hp") is not None else mhp)))
                    enemies_clean.append({
                        "name": str(en["name"])[:24],
                        "hp": hp,
                        "max_hp": mhp,
                        "stance": str(en.get("stance") or "戒备")[:16],
                        "intent": str(en.get("intent") or "观察动向")[:32],
                    })
            s["encounter"] = {
                "active": True,
                "name": str(enc_mut.get("name") or prev_enc.get("name") or "突发遭遇")[:30],
                "round": int(enc_mut.get("round") or (int(prev_enc.get("round") or 0) + 1)),
                "enemies": enemies_clean,
                "environment": [str(x)[:20] for x in (enc_mut.get("environment") or prev_enc.get("environment") or [])[:4]],
            }
            if not prev_enc.get("active"):
                deltas.append(f"⚔️ 进入遭遇：{s['encounter']['name']}")

    # 13. Programmatic DoT (Damage over Time) from active conditions (燃烧/流血/剧毒)
    status_mod = evaluate_status_modifiers(s.get("status_tags") or [])
    if hp_key and status_mod["dot_ticks"] and turn_no > 0:
        for dot in status_mod["dot_ticks"]:
            res[hp_key] = max(0, int(res[hp_key]) - int(dot["dmg"]))
            deltas.append(f"🔥 {dot['tag']} 持续伤害 -{dot['dmg']}")

    # 13b. D&D 5e Concentration Check when protagonist takes HP damage while maintaining an active skill
    hp_loss = max(0, hp_before - int(res[hp_key])) if hp_key else 0
    if hp_loss > 0:
        active_skills = [sk for sk in skills if sk.get("active")]
        if active_skills:
            attrs = s.get("attrs") or {}
            con_val = int(attrs.get("体质") or attrs.get("体魄") or next(iter(attrs.values()), 2))
            conc = resolve_concentration_check(con_val, hp_loss)
            for sk in active_skills:
                if conc["maintained"]:
                    deltas.append(f"🛡️ 专注豁免成功({conc['total']}≥DC{conc['dc']})：维持「{sk['name']}」")
                else:
                    sk["active"] = False
                    deltas.append(f"💥 专注被打断({conc['total']}<DC{conc['dc']})：「{sk['name']}」停转")

    # 13c. CoC 7e Skill Improvement Tick on successful skill check
    tick_sk_name = str(mutations.get("_tick_skill") or "").strip()
    if tick_sk_name:
        sk_obj = next((x for x in skills if x.get("name") == tick_sk_name), None)
        if sk_obj and not sk_obj.get("improve_tick"):
            sk_obj["improve_tick"] = True
            deltas.append(f"✓ CoC技能打勾：{tick_sk_name}（长休结算成长）")

    # 13d. Encounter Action Economy slots synced to active ruleset
    if isinstance(s.get("encounter"), dict) and s["encounter"].get("active"):
        rs_id = str(mutations.get("_ruleset_id") or "wuji_hybrid")
        if rs_id == "pf2e":
            s["encounter"]["action_slots"] = ["行动 ◆", "行动 ◆", "行动 ◆", "反应 ↺"]
        elif rs_id == "dos2":
            s["encounter"]["action_slots"] = ["AP 1", "AP 2", "AP 3", "AP 4"]
        elif rs_id == "coc7e":
            s["encounter"]["action_slots"] = ["先手行动", "闪避 / 反击"]
        else:
            s["encounter"]["action_slots"] = ["动作 ●", "附赠 ◆", "反应 ↺"]

    # 14. Programmatic Surface Combo damage & battlefield mutation
    combo = mutations.get("_surface_combo")
    if isinstance(combo, dict):
        deltas.append(f"⚡ 地表联动：{combo['combo']}")
        if combo.get("player_tag") and combo["player_tag"] not in tags:
            tags.append(combo["player_tag"])
        enc_cur = s.get("encounter")
        if isinstance(enc_cur, dict) and enc_cur.get("active"):
            if combo.get("new_surface") and combo["new_surface"] not in enc_cur.get("environment", []):
                enc_cur.setdefault("environment", []).append(combo["new_surface"])
            for en in enc_cur.get("enemies") or []:
                if int(combo.get("enemy_dmg") or 0) > 0:
                    en["hp"] = max(0, int(en.get("hp", 10)) - int(combo["enemy_dmg"]))
                if combo.get("enemy_condition"):
                    en["stance"] = combo["enemy_condition"]

    # 15. Programmatic Death Saves state machine when HP hits 0
    if hp_key and int(res.get(hp_key, 1)) <= 0:
        ds = s.get("death_saves") or {}
        if not ds.get("active"):
            s["death_saves"] = {"active": True, "successes": 0, "failures": 0}
            deltas.append("☠️ 生命归零：进入濒死（需掷死亡豁免）")
    elif hp_key and int(res.get(hp_key, 1)) > 0 and (s.get("death_saves") or {}).get("active"):
        s["death_saves"] = {"active": False, "successes": 0, "failures": 0}

    # 16. World Time & Weather cycle (advances automatically every 3 turns)
    wt = s.setdefault("world_time", {"day": 1, "period": "黄昏", "weather": "阴云"})
    periods = ["清晨", "正午", "黄昏", "深夜"]
    if turn_no > 0 and turn_no % 3 == 0:
        cur_idx = periods.index(wt.get("period")) if wt.get("period") in periods else 0
        nxt_idx = (cur_idx + 1) % len(periods)
        wt["period"] = periods[nxt_idx]
        if nxt_idx == 0:
            wt["day"] = int(wt.get("day") or 1) + 1
        deltas.append(f"🕒 第{wt['day']}天·{wt['period']}")
        for cal_ev in check_due_calendar_events(s):
            deltas.append(f"📅 今日日程到来：{cal_ev['title']}")
    if mutations.get("weather"):
        wt["weather"] = str(mutations["weather"]).strip()[:12]

    # 17. Consequence Chronicle (major choices, promises, grudges & key clues)
    chron = s.setdefault("chronicle", [])
    for ch in (mutations.get("chronicle_add") or []):
        txt = str(ch or "").strip()[:80]
        if txt and txt not in chron:
            chron.append(txt)
            deltas.append(f"📜 记入编年史：{txt[:24]}")
    if len(chron) > 20:
        s["chronicle"] = chron[-20:]

    return s, npc_list, clock_list, deltas


async def adjudicate_turn(
    *,
    player_input: str,
    mode: str,
    turn_no: int,
    intent: dict[str, Any],
    state: dict[str, Any],
    npcs: list[dict[str, Any]],
    clocks: list[dict[str, Any]],
    recent_history: list[dict[str, Any]],
    enable_checks: bool = True,
    pacing_speed: str = "fast",
    provider: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Produces a structured, verified Event before the Writer writes a single word."""
    if turn_no == 0:
        entry_mode = str(intent.get("entry_mode") or "native")
        start_mode = str(intent.get("start_mode") or "fresh")
        isekai_trope = str(intent.get("isekai_trope") or "")
        if start_mode == "qa":
            return {
                "event_summary": f"欢迎来到「{intent.get('world_name') or '无界'}」——一切从简，先用轻松的开局问答定下你想怎么玩！",
                "world_reactions": "像无界 1.0 早期版本那样，用轻松友好的引路人/神明口吻和玩家聊几句，问清楚玩家想以什么身份起步、想走平稳升级还是轻松日常（甚至带点俏皮暧昧互动）、想要什么初始小特长，完全由玩家自己决定开局！",
                "emotional_beat": "自由问答建角",
                "check": None,
                "mutations": {},
                "hook_seed": "把开局决定权完全交还给玩家，给出 3-4 个轻松有趣的快捷起步方向，也欢迎玩家自由发挥",
                "suggested_options": [],
            }
        fsm_ctx_t0 = state.get("_fsm_ctx") if isinstance(state.get("_fsm_ctx"), dict) else None
        mig_t0 = (fsm_ctx_t0 or {}).get("migration") if isinstance(fsm_ctx_t0, dict) else None
        if isinstance(mig_t0, dict) and mig_t0.get("active") and int(mig_t0.get("phase", 5)) == 0:
            return {
                "event_summary": f"现代现实世界起步：{state.get('location') or '现实世界'}，一切异变尚未降临。",
                "world_reactions": mig_t0.get("adjudicator_note") or "纯粹写现代现实世界的真实日常与人物处境，严禁提前剧透异世界！",
                "emotional_beat": "现实世界·日常起步",
                "check": None,
                "mutations": {},
                "hook_seed": "在真实现代生活里留下一个具体的日常行动点或隐约异样，交给玩家做第一个选择",
                "suggested_options": [],
            }
        if isekai_trope == "underworld":
            wr = "必须演出《莽荒纪》式「地府轮回·带记忆投胎」序章！主角刚离世魂入幽冥古殿，判官审功德、观奇图顿悟灵光，并在孟婆汤/轮回道前留下关键抉择，本回合停在投胎转世前等玩家做选择！"
            beat = "地府轮回·功德赐缘"
            hook = "判官审完功德、前方就是轮回道与孟婆庄，你可以观想殿中奇图、向判官讨要机缘或想办法保住记忆"
        elif isekai_trope == "goddess":
            wr = "必须完整演出经典的「面见神明·转生谈判」序章！神明用鲜活吐槽或愧疚语气交代离世原因，并当场摆出3个离谱又诱人的专属外挂/神装任玩家挑选（也留出讨价还价或把神明拐下去的余地），本回合绝不提前降临城镇！"
            beat = "面见神明·挑选外挂"
            hook = "神明笑眯眯或手忙脚乱地催你选外挂，等你开口提条件或做选择"
        elif isekai_trope == "summon":
            wr = "必须完整演出「王宫召唤·测废逆袭」序章！魔法阵亮起落地王宫，鉴定水晶把主角的逆天隐藏技能误判成无用杂役，周围贵族轻视嗤笑，但主角自己看到了逆天隐藏词条！"
            beat = "王宫召唤·测废反差"
            hook = "贵族正准备打发你走，你可以当场怼回去、趁机敲竹杠要盘缠、或潇洒离场试外挂"
        elif isekai_trope == "world_voice":
            wr = "必须完整演出「世界之声·连爆独有技能」序章！前世执念触发【世界之声】接连刷屏赐予离谱独有技能，睁眼落地异世界，立刻感受到新能力的强大与好玩！"
            beat = "世界之声·神技觉醒"
            hook = "睁眼看到异世界天空与发光的新技能，眼前立刻出现第一个可以试手的契机"
        elif entry_mode == "trans":
            wr = "必须先完整写出主角从现代穿越/转生到异世界的落地过程与现代人震惊吐槽，再顺势引出眼前在场人物与开局钩子！"
            beat = "穿越落地与反差强钩子"
            hook = "留下一个立刻能动手、吐槽或追问的具体眼前变数"
        elif entry_mode == "game":
            wr = "必须先写出游戏停服/登入异变、感官变真实与系统规则落地的瞬间，再顺势引出眼前活生生的NPC与开局冲突！"
            beat = "游戏穿越与感官震撼"
            hook = "留下一个立刻能动手、吐槽或追问的具体眼前变数"
        else:
            wr = "用极具小说画面感与活生生的人物对话直接拉开序幕，自然交代世界现状与眼前目标。"
            beat = "开篇定调与强钩子"
            hook = "留下一个立刻能动手、吐槽或追问的具体眼前变数"
        return {
            "event_summary": intent.get("opening_hook") or "故事正式拉开帷幕。",
            "world_reactions": wr,
            "emotional_beat": beat,
            "check": None,
            "mutations": {},
            "hook_seed": hook,
            "suggested_options": [],
        }

    # Anti-stall pacing enforcement: respect 'free' (early Wuji 1.0 relaxed mode) with ZERO pushy rushing!
    recent_beats = [str((h.get("event") or {}).get("emotional_beat") or "") for h in recent_history[-3:]]
    buildup_streak = sum(1 for b in recent_beats if b in ("蓄力", "铺垫", "推进", ""))
    full_clocks = [c["name"] for c in clocks if int(c.get("filled") or 0) >= int(c.get("size") or 6)]
    pacing_directive = ""
    if pacing_speed == "free":
        pacing_directive = (
            "\n【☁️ 自由慢游模式（初版 1.0 手感）——最高优先级】"
            "彻底放慢节奏，100% 顺着玩家的兴致走！玩家想平稳修炼打磨境界、想逛街吃饭、想和同伴/喜欢的角色轻松闲聊打趣或发展俏皮暧昧日常，就细水长流地陪着演！"
            "严禁催进度、严禁强行切场景、严禁突然空降莫名其妙的危机或主线催命！"
        )
    elif full_clocks:
        pacing_directive = (
            f"\n【强制爆发指令——进度钟「{'、'.join(full_clocks)}」已满！】"
            "严禁继续蓄力或原地扯皮！本回合必须兑现爆发/转折/冲突结果或给出明确收获/新地点/新任务，把emotional_beat设为「爆发」或「转场」或「收获」。"
        )
    elif buildup_streak >= 2 or pacing_speed == "fast":
        pacing_directive = (
            f"\n【紧凑推进与爽点波峰指令】最近已连续 {buildup_streak} 回合偏铺垫，请立刻制造一个**痛快的爽点波峰**（如：主角金手指/技能超规格发力让旁人下巴掉一地、破格获得强力装备或新技能、捡漏发财、傲娇对手吃瘪、或爽快升级/解锁新地图）！慷慨给正反馈，绝不抠门平淡！"
        )

    fsm_ctx = state.get("_fsm_ctx") if isinstance(state.get("_fsm_ctx"), dict) else None
    if fsm_ctx and fsm_ctx.get("adjudicator_directive"):
        pacing_directive += "\n" + str(fsm_ctx["adjudicator_directive"])

    isekai_trope = str(intent.get("isekai_trope") or "")
    cur_loc = str(state.get("location") or "")
    if isekai_trope == "goddess" and turn_no <= 2 and any(k in cur_loc for k in ("神", "转生", "纯白", "星空", "空间")):
        pacing_directive += (
            "\n【面见神明谈判兑现指令】主角目前仍在转生神明空间！如果玩家本回合选定了外挂/神装、讨价还价成功、或要把神明本人一起拐去异世界："
            "请务必通过 `skills_add` / `items_add` / `talents_add` **真真切切把玩家要到的外挂写入状态**（若拐走神明则把她保留为同行NPC），"
            "并在谈判敲定后立刻用 `location_move` 把主角白光一闪正式传送到异世界初始城镇！"
        )

    inv_names = [f"{x['name']}×{x['quantity']}" for x in (state.get("inventory") or [])]
    skills = state.get("skills") or []
    talents = state.get("talents") or []
    npc_brief = [f"{n['name']}({n.get('role','')},微状态:{n.get('micro_status','')},态度:{n.get('attitude',0)})" for n in npcs[-8:]]
    hist_brief = "\n".join(
        f"T{h['turn_no']} 玩家:{h['player_input'][:120]} -> 叙事:{h['narrative'][:220]}"
        for h in recent_history[-4:]
    )

    mode_rule = (
        "【模式：🔮 导演意念】玩家正在以导演视角微调事件/埋入奇遇/调整设定。"
        "你必须接纳其方向并自然缝合进当前场景与既有伏笔中。"
        if mode == "intent"
        else "【模式：⌨️ 照实行动】严格受世界规则与背包约束！若玩家宣称使用背包里根本没有的物品或违背常识，必须判定失败/摸空，绝不凭空变出物品；NPC 有自己的利益和脾气，可以拒绝或反击。"
    )

    ns = intent.get("narrative_structure") or {}
    ns_line = "｜".join(f"{k}={v}" for k, v in ns.items() if v)
    tags_line = "、".join(intent.get("selected_tags") or [])
    blueprint_line = (f"\n【本局叙事结构蓝图】{ns_line}" if ns_line else "") + (f"\n【核心标签】{tags_line}" if tags_line else "")
    ruleset_id = str(intent.get("ruleset_id") or "wuji_hybrid")
    ruleset = get_ruleset(ruleset_id)
    ruleset_line = f"\n{ruleset.get('adjudicator_directive', '')}" if ruleset.get("adjudicator_directive") else ""

    # Programmatic CRPG pre-turn mechanics: Equipment, Weather/Time, Conditions, Passive Skill Check, Surface Combo, Option Hard-Binding!
    equip_info = compute_equipment_bonuses(state.get("inventory") or [])
    env_rules = evaluate_world_environment_rules(state.get("world_time"), player_input)
    status_mod = evaluate_status_modifiers(state.get("status_tags") or [])
    passive_hit = roll_passive_check(state.get("attrs") or {}, state.get("skills") or [])
    active_surfaces = list((state.get("encounter") or {}).get("environment") or []) + env_rules["auto_surfaces"]
    surface_combo = resolve_surface_combo(active_surfaces, player_input)
    opt_binding = parse_option_check_intent(player_input, state.get("attrs") or {}, npcs) if mode != "intent" else None

    # Merge advantage/disadvantage from Status + Weather/Time + High Ground
    all_adv = list(status_mod["advantage_reasons"]) + list(env_rules["advantage_reasons"])
    all_disadv = list(status_mod["disadvantage_reasons"]) + list(env_rules["disadvantage_reasons"])
    enc_zone = str((state.get("encounter") or {}).get("zone") or "")
    if "高地" in enc_zone or "抢占高地" in player_input:
        all_adv.append("高地地形优势")
    cond_adv = "advantage" if (all_adv and not all_disadv) else ("disadvantage" if (all_disadv and not all_adv) else "normal")

    mech_hints = ""
    if equip_info["equipped_names"]:
        mech_hints += f"\n【已穿戴装备生效】{'、'.join(equip_info['equipped_names'])}（检定+{equip_info['check_bonus']}，护甲减伤{equip_info['armor']}，词条：{'、'.join(equip_info['traits']) or '常规'}）。"
    if cond_adv == "advantage":
        mech_hints += f"\n【机制优势】本回合因「{'、'.join(all_adv)}」自动获得优势/奖励骰。"
    elif cond_adv == "disadvantage":
        mech_hints += f"\n【机制劣势】本回合因「{'、'.join(all_disadv)}」自动受到劣势/惩罚骰。"
    if passive_hit:
        mech_hints += f"\n【被动技能洞察成功】{passive_hit['label']}！请在 world_reactions 中附带一条高「{passive_hit['attr']}」角色才能捕捉的实用细节（如好东西的藏处、滑稽破绽、地形捷径或占便宜的机会——不必强行扯阴谋！）。"
    if surface_combo:
        mech_hints += f"\n【环境地表联动触发】{surface_combo['combo']} —— {surface_combo['summary']}（已由引擎自动结算伤害与状态，请将其作为本回合核心战果！）"

    wt = state.get("world_time") or {"day": 1, "period": "黄昏", "weather": "阴云"}
    prof = state.get("profile") or {}
    prof_parts = [
        f"阵营:{prof.get('alignment')}" if prof.get("alignment") else "",
        f"核心概念:{prof.get('high_concept')}" if prof.get("high_concept") else "",
        f"致命缺陷:{prof.get('flaw')}" if prof.get("flaw") else "",
        f"信念:{prof.get('ideal')}" if prof.get("ideal") else "",
        f"羁绊:{prof.get('bond')}" if prof.get("bond") else "",
    ]
    prof_line = "｜".join(p for p in prof_parts if p)
    party_names = state.get("party") or []
    chron_tail = (state.get("chronicle") or [])[-5:]
    w_events = [f"{e.get('title')}({e.get('stage')},{e.get('progress')}/{e.get('max_stage')})" for e in (state.get("world_events") or [])[-3:]]
    w_news = [n.get("headline", "") for n in (state.get("world_news") or [])[-2:]]
    epithet = state.get("world_epithet") or ""
    imp = state.get("impression") or {}
    att = state.get("attention") or {}
    haven = state.get("haven") or {}
    cal_upcoming = [f"第{c.get('trigger_day')}天:{c.get('title')}({c.get('status')})" for c in (state.get("world_calendar") or []) if c.get("status") != "done"][:4]
    ambient = state.get("world_ambient") or {}
    world_ctx = "｜".join(
        x for x in (
            f"三维印象(名望{imp.get('fame',0)}/气场{imp.get('aura',0)}/信用{imp.get('trust',0)})" if any(imp.values()) else "",
            f"当地关注度:{att.get('level',0)}({att.get('reason','')})" if att.get("level") else "",
            f"专属据点:{haven.get('name')}Lv.{haven.get('level',1)}({','.join(haven.get('facilities') or [])})" if haven.get("name") else "",
            f"日程:{'、'.join(cal_upcoming)}" if cal_upcoming else "",
            f"宏观氛围:{ambient.get('name')}({ambient.get('trend','')})" if ambient.get("name") else "",
        ) if x
    )
    npc_lives_brief = [f"{nl.get('name')}@{nl.get('location')}:{nl.get('offscreen_action')}" for nl in (state.get("npc_lives") or [])[-4:]]
    threads_brief = [f"[{t.get('kind')}]{t.get('title')}({t.get('progress')}/{t.get('max_progress')}):{t.get('next_beat')}" for t in (state.get("plot_threads") or [])[-4:]]
    due_ripples = state.get("_due_ripples_now") or []
    ripple_directive = (
        "\n【⚡ 延时因果本回合引爆！必须落地！】" + "；".join(f"因「{r.get('cause')}」导致「{r.get('effect')}」" for r in due_ripples)
        if due_ripples
        else ""
    )

    solo_mode = bool((intent.get("mechanics") or {}).get("solo_mode"))
    solo_line = "\n【独行侠模式】主角偏好独自闯荡，绝不强行安排队友跟随，聚焦主角个人智谋与成长。" if solo_mode else ""

    prompt = f"""你是 AI 跑团的事件裁定官（Event Adjudicator），不写小说正文，只输出本回合的结构化客观事件。
注意：严禁替玩家决定下一步动作或心理结论，只裁定“世界与 NPC 对玩家这一步的真实反馈”。

{mode_rule}{ruleset_line}{solo_line}{mech_hints}{ripple_directive}
【世界与主角】{intent.get('world_name')}｜第{wt.get('day',1)}天·{wt.get('period','黄昏')}·{wt.get('weather','阴云')}｜主角：{state.get('name')}（{state.get('identity')}{('·世称「' + epithet + '」') if epithet else ''}）｜位置：{state.get('location')}{blueprint_line}
{('【当前世界大事件/暗流】' + '；'.join(w_events)) if w_events else ''}
{('【街头最新传闻】' + '；'.join(w_news)) if w_news else ''}
{('【活世界状态(印象/热度/据点/日程/氛围)】' + world_ctx) if world_ctx else ''}
{('【NPC幕后生活与位置】' + '；'.join(npc_lives_brief)) if npc_lives_brief else ''}
{('【明暗双线进度】' + '；'.join(threads_brief)) if threads_brief else ''}
{('【角色档案(阵营/缺陷/羁绊)】' + prof_line) if prof_line else ''}
{('【同行小队成员】' + '、'.join(party_names)) if party_names else ''}
{('【重大因果编年史】' + '；'.join(chron_tail)) if chron_tail else ''}
【权威属性】{json.dumps(state.get('attrs') or {}, ensure_ascii=False)}
【权威资源】{json.dumps(state.get('resources') or {}, ensure_ascii=False)}
【权威背包】{', '.join(inv_names) or '空'}
【技能】{', '.join(x['name'] for x in skills) or '无'}
【天赋】{', '.join(talents) or '无'}
【在场/已知NPC】{'; '.join(npc_brief) or '无'}
【进度钟】{json.dumps(clocks, ensure_ascii=False)}
【最近剧情】
{hist_brief or '无'}

【本回合玩家输入】{player_input}{pacing_directive}

请以「金牌戏剧导演」视角裁定本回合（严禁无聊的记账式原地兜圈！）：
1. **【绝对尊重玩家喊停 & 禁谜语人——最高优先级】**：
   - 普通 NPC 必须说痛快大白话：问路给方向、买卖报价、知道就直说、不知道就说不知道！**严禁让普通 NPC 说「不要知道太多比较好 / 别多问 / 别多嘴 / 你不该知道 / 现在还不是时候 / 水很深」等谜语人台词！**
   - **一旦玩家说「不管了 / 谁在乎 / 懒得管 / 换地方」**：**必须 100% 彻底掐断刚才那条线索或神秘人**！严禁下一回合又冒出同一张标签、神秘脚步声或压低嗓子的偷听者追上来纠缠，立刻顺着玩家此刻想干的事给痛快的正向收获！
2. **【金手指真出货 & 爽快正反馈】**：如果玩家带有系统/抽卡/外挂/捡漏，或者正在主动翻找、探索、修炼、触发系统，**绝不抠门只给 `经验 +5` 和废铜烂铁**！请慷慨通过 `items_add`、`skills_add`、`resource_delta` 真的给玩家爆出**能立刻装进背包派上用场的酷炫装备、稀有技能、抽卡金光或可观金钱**，让每 1–2 回合都有实打实的变强与收获爽感！
3. **克制节流（详写略写）**：`map_discover` 只填**大区域地名**；`quest_add` 与 `clues_add` 只在真正重大时才填（否则留 `[]`）；非必要字段留空！
4. **优先给出 3–4 条紧贴眼前乐子、金手指/系统与背包物品的行动选项（`suggested_options`）**，带 `[感知]/[话术]/[力量]/[潜行]` 等检定标签。

只输出合法 JSON（把 `suggested_options` 放前面防止截断）：
{{"suggested_options":["[话术] 具体行动1","[感知] 具体行动2","结合背包物品或系统的具体行动3"],"risky":false,"check_spec":{{"action":"","attr":"","skill":"","talent":"","dc":55}},"event_summary":"1-2句有张力的客观结果","world_reactions":"NPC态度、动作、爽点反馈或意外收获","emotional_beat":"爆发/冲突/反转/收获/转场/日常","hook_seed":"回合末立刻让人想点下一回合的钩子","mutations":{{"location":"","resource_delta":{{}},"items_add":[],"items_delta":[],"skills_add":[],"skill_progress":[],"status_add":[],"status_remove":[],"npcs_update":[{{"name":"","role":"","speaking_style":"","micro_status":"2-6字动作神态","attitude_delta":0,"memoir_note":""}}],"clock_ticks":[{{"name":"","delta":1}}],"clock_new":[],"map_discover":[],"quest_add":[],"quest_complete":[],"quest_fail":[],"clues_add":[],"xp_gain":0,"factions_delta":[],"encounter":null,"weather":"","chronicle_add":[]}}}}"""

    raw = await llm_client.complete(
        [{"role": "user", "content": prompt}],
        provider=provider,
        model=model,
        temperature=0.35,
        max_tokens=1400,
    )
    ev = _extract_json(raw) or {
        "risky": False,
        "event_summary": "世界对你的行动做出了直接回应。",
        "world_reactions": "",
        "emotional_beat": "推进",
        "hook_seed": "",
        "mutations": {},
    }
    ev["debug"] = {
        "buildup_streak": buildup_streak,
        "full_clocks": full_clocks,
        "pacing_mode": pacing_speed,
        "enable_checks": enable_checks,
        "adjudicator_prompt": prompt[:3500],
        "adjudicator_raw": raw[:2000],
    }

    # Programmatic resolution if risky OR option had an explicit `[感知]/[话术]/[力量]` hard-binding tag!
    check_result = None
    if enable_checks and (ev.get("risky") or opt_binding) and mode != "intent":
        spec = ev.get("check_spec") or {}
        attrs = state.get("attrs") or {}
        attr_name = (opt_binding["attr"] if opt_binding else "") or str(spec.get("attr") or "").strip()
        if attr_name not in attrs:
            attr_name = next(iter(attrs.keys()), "体魄")
        attr_val = int(attrs.get(attr_name) or 2)

        sk_want = str(spec.get("skill") or "").strip()
        sk = next((x for x in skills if x.get("name") == sk_want), None)
        sk_bonus = (
            round(float(sk.get("coefficient", 1.5)) * (1 + float(sk.get("proficiency", 0)) / 100)) if sk else 0
        ) + int(equip_info.get("check_bonus") or 0)

        tl_want = str(spec.get("talent") or "").strip()
        tl_match = next(
            (t for t in talents if tl_want and (t == tl_want or t.split("（")[0].split("(")[0].strip() == tl_want or tl_want in t)),
            None,
        )
        tl_bonus = 10 if tl_match else 0

        # Combine LLM situational advantage with programmatic condition + weather + high ground advantage
        llm_adv = str(spec.get("advantage") or "normal")
        if llm_adv == "normal":
            final_adv = cond_adv
        elif cond_adv == "normal" or llm_adv == cond_adv:
            final_adv = llm_adv
        else:
            final_adv = "normal"

        check_result = resolve_check_by_ruleset(
            ruleset_id=ruleset_id,
            action=(opt_binding["action"] if opt_binding else "") or str(spec.get("action") or "风险检定"),
            attr_name=attr_name,
            attr_value=attr_val,
            skill_name=sk["name"] if sk else "",
            skill_bonus=sk_bonus,
            talent_name=tl_match.split("（")[0].split("(")[0].strip() if tl_match else "",
            talent_bonus=tl_bonus,
            dc=int((opt_binding["dc"] if opt_binding else 0) or spec.get("dc") or 55),
            advantage=final_adv,
            hunger=int((state.get("resources") or {}).get("失控值", 1)),
        )
        if equip_info["check_bonus"] > 0:
            check_result["equip_bonus"] = equip_info["check_bonus"]
        if opt_binding and opt_binding.get("opposed_npc"):
            check_result = attach_opposed_npc_roll(check_result, opt_binding["opposed_npc"], ruleset_id)
    ev["check"] = check_result
    ev["equip_info"] = equip_info
    if passive_hit:
        ev["passive_check"] = passive_hit
    if surface_combo:
        ev["surface_combo"] = surface_combo
        ev.setdefault("mutations", {})["_surface_combo"] = surface_combo
    return ev
