"""Multi-System TRPG & CRPG Ruleset Engine (D&D 5e SRD / CoC 7e / PF2e / DOS2 / Wuji Hybrid).

Loads local rulebooks and downloaded CC-BY-4.0 Open5e SRD JSON files from `data/rulesets/`,
provides authoritative dice resolution for every system (Advantage/Disadvantage, CoC Bonus/Penalty
tens-die, PF2e +/-10 four degrees of success, SAN checks), and supplies prompt directives for
Layer 2 (Adjudicator) and Layer 3 (Writer).
"""
from __future__ import annotations

import json
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Any

RULESETS_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "rulesets"


def _load_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


@lru_cache(maxsize=1)
def load_rulebooks() -> dict[str, Any]:
    return _load_json(RULESETS_DIR / "rulebooks.json", {"rulesets": [], "elemental_combos": [], "conditions_zh": []})


@lru_cache(maxsize=1)
def load_srd_compendium() -> dict[str, Any]:
    conds = _load_json(RULESETS_DIR / "dnd5e_srd_conditions.json", {}).get("results") or []
    spells = _load_json(RULESETS_DIR / "dnd5e_srd_spells.json", {}).get("results") or []
    weapons = _load_json(RULESETS_DIR / "dnd5e_srd_weapons.json", {}).get("results") or []
    classes = _load_json(RULESETS_DIR / "dnd5e_srd_classes.json", {}).get("results") or []
    return {
        "counts": {
            "conditions": len(conds),
            "spells": len(spells),
            "weapons": len(weapons),
            "classes": len(classes),
        },
        "conditions": [
            {
                "name": c.get("name", ""),
                "desc": " ".join(d.get("desc", "") for d in (c.get("descriptions") or []) if isinstance(d, dict))[:360]
                or str(c.get("desc") or "")[:360],
            }
            for c in conds
        ],
        "spells": [
            {
                "name": s.get("name", ""),
                "level": s.get("level", 0),
                "school": (s.get("school") or {}).get("name", "") if isinstance(s.get("school"), dict) else str(s.get("school") or ""),
                "casting_time": s.get("casting_time", ""),
                "range": s.get("range_text") or s.get("range", ""),
                "desc": str(s.get("desc") or "")[:300],
            }
            for s in spells
        ],
        "weapons": [
            {
                "name": w.get("name", ""),
                "damage": w.get("damage_dice", ""),
                "damage_type": (w.get("damage_type") or {}).get("name", "") if isinstance(w.get("damage_type"), dict) else str(w.get("damage_type") or ""),
                "is_simple": w.get("is_simple", True),
                "range": w.get("range", 0),
            }
            for w in weapons
        ],
        "classes": [
            {
                "name": cl.get("name", ""),
                "hit_dice": cl.get("hit_dice", ""),
                "desc": str(cl.get("desc") or "")[:240],
            }
            for cl in classes
        ],
    }


def get_ruleset(ruleset_id: str | None) -> dict[str, Any]:
    books = load_rulebooks().get("rulesets") or []
    for r in books:
        if r.get("id") == ruleset_id:
            return r
    return books[0] if books else {"id": "wuji_hybrid", "name": "无界融合 CRPG", "dice_core": "d100_roll_over"}


def get_rulesets_payload() -> dict[str, Any]:
    rb = load_rulebooks()
    srd = load_srd_compendium()
    return {
        "license_notice": rb.get("license_notice", ""),
        "rulesets": rb.get("rulesets") or [],
        "elemental_combos": rb.get("elemental_combos") or [],
        "conditions_zh": rb.get("conditions_zh") or [],
        "srd": srd,
    }


def resolve_check_by_ruleset(
    *,
    ruleset_id: str = "wuji_hybrid",
    action: str,
    attr_name: str,
    attr_value: int,
    skill_name: str = "",
    skill_bonus: int = 0,
    talent_name: str = "",
    talent_bonus: int = 0,
    dc: int = 60,
    advantage: str = "normal",  # normal | advantage | disadvantage
    hunger: int = 1,
) -> dict[str, Any]:
    """Authoritative multi-system check resolver."""
    rs = get_ruleset(ruleset_id)
    core = rs.get("dice_core", "d100_roll_over")

    # 1. D&D 5e / BG3 (d20 + mod + prof vs DC 10-25, Advantage/Disadvantage 2d20)
    if core == "d20":
        r1 = secrets.randbelow(20) + 1
        r2 = secrets.randbelow(20) + 1
        if advantage == "advantage":
            die, rolls = max(r1, r2), [r1, r2]
        elif advantage == "disadvantage":
            die, rolls = min(r1, r2), [r1, r2]
        else:
            die, rolls = r1, [r1]
        # Map 1-10 Wuji attr cleanly to 5e modifier (-1 to +6)
        attr_mod = max(-1, min(6, int(attr_value) - 1))
        prof = 2 if skill_name else 0
        t_mod = 2 if talent_bonus > 0 else 0
        # Convert 35-90 DC scale cleanly to 5e DC (10-22) if needed
        dc_5e = dc if dc <= 28 else max(10, min(22, round(dc / 4)))
        total = die + attr_mod + prof + t_mod
        if die == 20:
            outcome = "大成功"
        elif die == 1:
            outcome = "大失败"
        elif total >= dc_5e:
            outcome = "成功"
        else:
            outcome = "失败"
        return {
            "ruleset": "dnd5e",
            "formula": "2d20取高" if advantage == "advantage" else ("2d20取低" if advantage == "disadvantage" else "1d20"),
            "rolls": rolls,
            "action": action[:24],
            "attr": attr_name,
            "attr_value": attr_value,
            "skill": skill_name,
            "skill_bonus": prof,
            "talent": talent_name,
            "talent_bonus": t_mod,
            "die": die,
            "total": total,
            "dc": dc_5e,
            "advantage": advantage,
            "outcome": outcome,
            "success": outcome in ("成功", "大成功"),
            "luck_needed": 0,
        }

    # 2. Pathfinder 2e (d20 + +/-10 Four Degrees of Success + Nat 20/1 step shift)
    if core == "pf2e_d20":
        r1 = secrets.randbelow(20) + 1
        r2 = secrets.randbelow(20) + 1
        if advantage == "advantage":
            die, rolls = max(r1, r2), [r1, r2]
        elif advantage == "disadvantage":
            die, rolls = min(r1, r2), [r1, r2]
        else:
            die, rolls = r1, [r1]
        attr_mod = max(0, min(7, int(attr_value)))
        prof = 3 if skill_name else 0
        t_mod = 2 if talent_bonus > 0 else 0
        dc_pf = dc if dc <= 30 else max(12, min(26, round(dc / 3.8)))
        total = die + attr_mod + prof + t_mod
        # Base degree: 0=大失败, 1=失败, 2=成功, 3=大成功
        if total >= dc_pf + 10:
            deg = 3
        elif total >= dc_pf:
            deg = 2
        elif total <= dc_pf - 10:
            deg = 0
        else:
            deg = 1
        if die == 20:
            deg = min(3, deg + 1)
        elif die == 1:
            deg = max(0, deg - 1)
        names = ["大失败", "失败", "成功", "大成功"]
        outcome = names[deg]
        return {
            "ruleset": "pf2e",
            "formula": "PF2e 1d20(±10四级)",
            "rolls": rolls,
            "action": action[:24],
            "attr": attr_name,
            "attr_value": attr_value,
            "skill": skill_name,
            "skill_bonus": prof,
            "talent": talent_name,
            "talent_bonus": t_mod,
            "die": die,
            "total": total,
            "dc": dc_pf,
            "advantage": advantage,
            "outcome": outcome,
            "success": deg >= 2,
            "luck_needed": 0,
        }

    # 3. Call of Cthulhu 7e (d100 roll-under + Bonus/Penalty tens-die + Regular/Hard/Extreme)
    if core == "coc_d100_under":
        ones = secrets.randbelow(10)
        tens1 = secrets.randbelow(10) * 10
        tens2 = secrets.randbelow(10) * 10
        v1 = 100 if (tens1 == 0 and ones == 0) else (tens1 + ones)
        v2 = 100 if (tens2 == 0 and ones == 0) else (tens2 + ones)
        if advantage == "advantage":  # Bonus die: lower tens is better
            die, rolls = min(v1, v2), [v1, v2]
            formula = "CoC 奖励骰(取低)"
        elif advantage == "disadvantage":  # Penalty die: higher tens is worse
            die, rolls = max(v1, v2), [v1, v2]
            formula = "CoC 惩罚骰(取高)"
        else:
            die, rolls = v1, [v1]
            formula = "CoC 1d100向下"
        target = max(20, min(90, int(attr_value) * 12 + (15 if skill_name else 0) + (10 if talent_bonus > 0 else 0)))
        hard = target // 2
        extreme = target // 5
        fumble_min = 96 if target < 50 else 100
        if die == 1:
            outcome = "大成功"
        elif die >= fumble_min:
            outcome = "大失败"
        elif die <= extreme:
            outcome = "极难成功"
        elif die <= hard:
            outcome = "困难成功"
        elif die <= target:
            outcome = "普通成功"
        else:
            outcome = "失败"
        luck_needed = (die - target) if outcome == "失败" else 0
        return {
            "ruleset": "coc7e",
            "formula": formula,
            "rolls": rolls,
            "action": action[:24],
            "attr": attr_name,
            "attr_value": attr_value,
            "skill": skill_name,
            "skill_bonus": 15 if skill_name else 0,
            "talent": talent_name,
            "talent_bonus": 10 if talent_bonus > 0 else 0,
            "die": die,
            "total": die,
            "dc": target,
            "hard": hard,
            "extreme": extreme,
            "advantage": advantage,
            "outcome": outcome,
            "success": outcome in ("普通成功", "困难成功", "极难成功", "大成功"),
            "luck_needed": luck_needed,
        }

    # 4. PbtA (2d6 + mod: 10+ full success / 7-9 mixed success / 6- fail + Mark XP!)
    if core == "pbta_2d6":
        if advantage == "advantage":
            raw3 = sorted([secrets.randbelow(6) + 1 for _ in range(3)], reverse=True)
            rolls, die_sum, formula = raw3, raw3[0] + raw3[1], "PbtA 3d6取高2"
        elif advantage == "disadvantage":
            raw3 = sorted([secrets.randbelow(6) + 1 for _ in range(3)])
            rolls, die_sum, formula = raw3, raw3[0] + raw3[1], "PbtA 3d6取低2"
        else:
            r = [secrets.randbelow(6) + 1, secrets.randbelow(6) + 1]
            rolls, die_sum, formula = r, sum(r), "PbtA 2d6"
        mod = max(-1, min(3, int(attr_value) - 2)) + (1 if skill_name else 0) + (1 if talent_bonus > 0 else 0)
        total = die_sum + mod
        if total >= 10:
            outcome, ok, mark_xp = "完全成功 (10+)", True, 0
        elif total >= 7:
            outcome, ok, mark_xp = "代价成功 (7-9)", True, 0
        else:
            outcome, ok, mark_xp = "失败 (+25 XP)", False, 25
        return {
            "ruleset": "pbta",
            "formula": formula,
            "rolls": rolls,
            "action": action[:24],
            "attr": attr_name,
            "attr_value": attr_value,
            "skill": skill_name,
            "skill_bonus": 1 if skill_name else 0,
            "talent": talent_name,
            "talent_bonus": 1 if talent_bonus > 0 else 0,
            "die": die_sum,
            "total": total,
            "dc": 7,
            "advantage": advantage,
            "outcome": outcome,
            "success": ok,
            "mark_xp": mark_xp,
            "luck_needed": 0,
        }

    # 5. FATE Core (4dF: [-1, 0, +1] x 4 + attr vs Ladder DC 2..6)
    if core == "fate_4df":
        fudge = [secrets.randbelow(3) - 1 for _ in range(4)]
        die_sum = sum(fudge)
        adv_mod = 2 if advantage == "advantage" else (-2 if advantage == "disadvantage" else 0)
        sk_mod = 1 if skill_name else 0
        tl_mod = 2 if talent_bonus > 0 else 0
        dc_fate = dc if dc <= 8 else max(2, min(6, round(dc / 16)))
        total = die_sum + int(attr_value) + sk_mod + tl_mod + adv_mod
        if total - dc_fate >= 3:
            outcome, ok = "华丽成功 (+免费优势)", True
        elif total >= dc_fate:
            outcome, ok = "成功", True
        elif total == dc_fate - 1:
            outcome, ok = "险平/代价成功", True
        else:
            outcome, ok = "失败", False
        symbols = ["+" if v > 0 else ("-" if v < 0 else "○") for v in fudge]
        return {
            "ruleset": "fate",
            "formula": f"FATE 4dF [{''.join(symbols)}]",
            "rolls": fudge,
            "action": action[:24],
            "attr": attr_name,
            "attr_value": attr_value,
            "skill": skill_name,
            "skill_bonus": sk_mod,
            "talent": talent_name,
            "talent_bonus": tl_mod,
            "die": die_sum,
            "total": total,
            "dc": dc_fate,
            "advantage": advantage,
            "outcome": outcome,
            "success": ok,
            "luck_needed": 0,
        }

    # 6. World of Darkness / V5 Dice Pool (Nd10 >=6 + red Hunger/Corruption dice!)
    if core == "wod_pool":
        pool = max(2, min(10, int(attr_value) + (2 if skill_name else 0) + (1 if talent_bonus > 0 else 0) + (2 if advantage == "advantage" else (-2 if advantage == "disadvantage" else 0))))
        h_cnt = max(1, min(pool, int(hunger or 1)))
        normal_dice = [secrets.randbelow(10) + 1 for _ in range(pool - h_cnt)]
        hunger_dice = [secrets.randbelow(10) + 1 for _ in range(h_cnt)]
        all_dice = normal_dice + hunger_dice
        tens = sum(1 for d in all_dice if d == 10)
        h_tens = sum(1 for d in hunger_dice if d == 10)
        h_ones = sum(1 for d in hunger_dice if d == 1)
        successes = sum(1 for d in all_dice if d >= 6) + (tens // 2) * 2
        diff = dc if dc <= 7 else max(2, min(5, round(dc / 20)))
        if successes >= diff:
            if tens >= 2 and h_tens >= 1:
                outcome = "狂乱大成功 (失控越界!)"
            elif tens >= 2:
                outcome = "大成功"
            else:
                outcome = "成功"
            ok = True
        else:
            outcome = "兽性大失败 (失控反噬!)" if h_ones >= 1 else "失败"
            ok = False
        return {
            "ruleset": "wod",
            "formula": f"WoD {pool}d10 (含{h_cnt}失控骰)",
            "rolls": all_dice,
            "hunger_rolls": hunger_dice,
            "action": action[:24],
            "attr": attr_name,
            "attr_value": attr_value,
            "skill": skill_name,
            "skill_bonus": 2 if skill_name else 0,
            "talent": talent_name,
            "talent_bonus": 1 if talent_bonus > 0 else 0,
            "die": successes,
            "total": successes,
            "dc": diff,
            "advantage": advantage,
            "outcome": outcome,
            "success": ok,
            "luck_needed": 0,
        }

    # 7. Cyberpunk RED / Interlock (1d10 Exploding on 10 / Imploding on 1!)
    if core == "interlock_d10":
        d1 = secrets.randbelow(10) + 1
        rolls = [d1]
        exploded = 0
        if d1 == 10:
            d2 = secrets.randbelow(10) + 1
            rolls.append(d2)
            die_val = 10 + d2
            exploded = 1
            formula = f"1d10爆骰(10+{d2})"
        elif d1 == 1:
            d2 = secrets.randbelow(10) + 1
            rolls.append(-d2)
            die_val = 1 - d2
            exploded = -1
            formula = f"1d10反爆(1-{d2})"
        else:
            die_val = d1
            formula = "Interlock 1d10"
        adv_mod = 2 if advantage == "advantage" else (-2 if advantage == "disadvantage" else 0)
        sk_mod = 3 if skill_name else 0
        tl_mod = 2 if talent_bonus > 0 else 0
        dv = dc if dc <= 25 else max(11, min(21, round(dc / 3.8)))
        total = die_val + int(attr_value) * 2 + sk_mod + tl_mod + adv_mod
        if exploded == 1 and total >= dv:
            outcome, ok = "爆骰大成功!", True
        elif total >= dv:
            outcome, ok = "成功", True
        elif exploded == -1:
            outcome, ok = "反爆大失败!", False
        else:
            outcome, ok = "失败", False
        return {
            "ruleset": "cyberpunk",
            "formula": formula,
            "rolls": rolls,
            "action": action[:24],
            "attr": attr_name,
            "attr_value": attr_value,
            "skill": skill_name,
            "skill_bonus": sk_mod,
            "talent": talent_name,
            "talent_bonus": tl_mod,
            "die": die_val,
            "total": total,
            "dc": dv,
            "advantage": advantage,
            "outcome": outcome,
            "success": ok,
            "luck_needed": 0,
        }

    # 8. Default: Wuji Hybrid / DOS2 (d100 roll-over + Advantage/Disadvantage + Luck gap)
    r1 = secrets.randbelow(100) + 1
    r2 = secrets.randbelow(100) + 1
    if advantage == "advantage":
        die, rolls = max(r1, r2), [r1, r2]
        formula = "2d100优势取高"
    elif advantage == "disadvantage":
        die, rolls = min(r1, r2), [r1, r2]
        formula = "2d100劣势取低"
    else:
        die, rolls = r1, [r1]
        formula = "1d100"
    dc_clamped = max(10, int(dc))
    total = die + max(0, int(attr_value)) * 5 + skill_bonus + talent_bonus
    if total - dc_clamped >= 30:
        outcome = "大成功"
    elif total >= dc_clamped:
        outcome = "成功"
    elif dc_clamped - total >= 30:
        outcome = "大失败"
    else:
        outcome = "失败"
    luck_needed = (dc_clamped - total) if outcome == "失败" else 0
    return {
        "ruleset": rs.get("id", "wuji_hybrid"),
        "formula": formula,
        "rolls": rolls,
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
        "advantage": advantage,
        "outcome": outcome,
        "success": outcome in ("成功", "大成功"),
        "luck_needed": luck_needed,
    }


def resolve_san_check(current_san: int, loss_on_pass: int = 1, loss_on_fail: int = 6) -> dict[str, Any]:
    """CoC 7e Sanity (SAN) check: roll d100 <= SAN to resist; losing >=5 triggers 1d10 Bout of Madness table."""
    san = max(0, min(99, int(current_san)))
    die = secrets.randbelow(100) + 1
    passed = die <= san and die < 96
    loss = (secrets.randbelow(max(1, loss_on_pass)) + 1) if passed else (secrets.randbelow(max(1, loss_on_fail)) + 1)
    if passed and loss_on_pass == 0:
        loss = 0
    new_san = max(0, san - loss)
    bout = loss >= 5
    indefinite = san > 0 and (loss >= max(1, san // 5))
    symptom = None
    if bout or indefinite:
        madness_table = [
            "失忆：暂时遗忘最近数小时的经历",
            "心因性失能：视线模糊或双手剧烈颤抖（检定劣势）",
            "暴力倾向：情绪失控，对周遭产生强烈攻击冲动",
            "偏执妄想：坚信在场所有人都怀有恶意与阴谋",
            "极度恐慌：本能地想立刻逃离当前区域",
            "短暂昏厥：意识断片数秒，倒地失衡",
            "歇斯底里：无法克制地大笑、尖叫或语无伦次",
            "感官幻觉：看见/听见不存在的低语与扭曲影子",
            "突发恐惧症：对眼前的特定事物产生剧烈生理排斥",
            "突发躁狂症：执着于某个毫无意义的强迫行为",
        ]
        roll_10 = secrets.randbelow(10)
        symptom = f"疯狂({roll_10 + 1}号)：{madness_table[roll_10]}"
    return {
        "die": die,
        "san_before": san,
        "san_after": new_san,
        "passed": passed,
        "loss": loss,
        "bout_of_madness": bout,
        "indefinite_insanity": indefinite,
        "symptom": symptom,
        "outcome": "理智稳固" if passed else ("不定性疯狂！" if indefinite else ("疯狂发作！" if bout else "理智动摇")),
    }


def resolve_concentration_check(con_value: int, damage_taken: int) -> dict[str, Any]:
    """D&D 5e Concentration Saving Throw: DC = max(10, damage // 2) using 1d20 + CON mod."""
    dc = max(10, int(damage_taken) // 2)
    die = secrets.randbelow(20) + 1
    mod = max(-1, min(6, int(con_value) - 1))
    total = die + mod
    maintained = (die == 20) or (die != 1 and total >= dc)
    return {
        "die": die,
        "mod": mod,
        "total": total,
        "dc": dc,
        "maintained": maintained,
    }


def resolve_coc_skill_growth(skills: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """CoC 7e Improvement Phase (on Long Rest): roll 1d100 > proficiency for each ticked skill -> +1d10%."""
    improvements: list[dict[str, Any]] = []
    for sk in skills:
        if not sk.get("improve_tick"):
            continue
        prof = int(sk.get("proficiency") or 0)
        roll = secrets.randbelow(100) + 1
        sk["improve_tick"] = False
        if roll > prof or roll >= 96:
            gain = secrets.randbelow(10) + 1
            sk["proficiency"] = min(100, prof + gain)
            improvements.append({
                "name": sk["name"],
                "roll": roll,
                "before": prof,
                "after": sk["proficiency"],
                "gain": gain,
                "improved": True,
            })
        else:
            improvements.append({
                "name": sk["name"],
                "roll": roll,
                "before": prof,
                "after": prof,
                "gain": 0,
                "improved": False,
            })
    return improvements


# ---------------------------------------------------------------------------
# Pure World-Agnostic CRPG Mechanics Engines (Conditions / DoT / Surfaces / Passive Checks / Death Saves)
# ---------------------------------------------------------------------------

DISADV_KEYWORDS = ("中毒", "恐慌", "目盲", "致盲", "倒地", "束缚", "力竭", "疯狂", "眩晕", "震慑", "麻痹", "重伤", "受擒")
ADV_KEYWORDS = ("隐匿", "潜行", "隐形", "高地", "专注", "鼓舞", "蓄势", "占优", "掩体优势")
DOT_KEYWORDS = ("燃烧", "流血", "剧毒", "腐蚀", "辐射灼烧", "失血")


def evaluate_status_modifiers(status_tags: list[str]) -> dict[str, Any]:
    """Programmatically compute Advantage/Disadvantage & DoT damage from active status tags."""
    adv_reasons: list[str] = []
    disadv_reasons: list[str] = []
    dot_ticks: list[dict[str, Any]] = []
    for raw in (status_tags or []):
        tag = str(raw or "")
        if any(k in tag for k in ADV_KEYWORDS):
            adv_reasons.append(tag)
        if any(k in tag for k in DISADV_KEYWORDS):
            disadv_reasons.append(tag)
        if any(k in tag for k in DOT_KEYWORDS):
            dot_ticks.append({"tag": tag, "dmg": 2})

    # D&D 5e / CoC cancellation rule: advantage and disadvantage cancel 1-to-1
    if adv_reasons and not disadv_reasons:
        net = "advantage"
    elif disadv_reasons and not adv_reasons:
        net = "disadvantage"
    else:
        net = "normal"

    return {
        "net_advantage": net,
        "advantage_reasons": adv_reasons,
        "disadvantage_reasons": disadv_reasons,
        "dot_ticks": dot_ticks,
    }


def resolve_surface_combo(env_tags: list[str], player_input: str) -> dict[str, Any] | None:
    """DOS2 / BG3 deterministic elemental surface reaction engine (works in any setting: sci-fi, wasteland, fantasy, wuxia)."""
    env = " ".join(str(x) for x in (env_tags or []))
    act = str(player_input or "")
    if not env or not act:
        return None

    has_oil = any(k in env for k in ("油", "燃油", "漏油", "油脂", "汽油"))
    has_poison = any(k in env for k in ("毒", "毒雾", "毒液", "沼气", "瓦斯"))
    has_water = any(k in env for k in ("水", "积水", "潮湿", "雨", "血泊", "溪", "泥潭"))
    has_fire = any(k in env for k in ("火", "火海", "燃烧", "烈焰"))

    act_fire = any(k in act for k in ("火", "点燃", "燃烧", "引爆", "火折", "打火机", "火焰", "爆燃", "照明弹"))
    act_elec = any(k in act for k in ("电", "雷", "高压", "电池", "电击", "闪电", "电弧"))
    act_ice = any(k in act for k in ("冰", "霜", "冷冻", "液氮", "寒冰"))
    act_water = any(k in act for k in ("水", "泼水", "灭火", "喷淋", "洒水"))

    if has_oil and act_fire:
        return {
            "combo": "油面 + 火焰 → 剧烈爆燃",
            "enemy_dmg": 6,
            "enemy_condition": "燃烧",
            "new_surface": "熊熊火海",
            "player_tag": "",
            "summary": "你引燃了现场的油面！剧烈爆燃席卷战场，敌方遭受重创并陷入【燃烧】！",
        }
    if has_poison and act_fire:
        return {
            "combo": "毒雾/瓦斯 + 火焰 → 殉爆",
            "enemy_dmg": 8,
            "enemy_condition": "燃烧",
            "new_surface": "焦灼火场",
            "player_tag": "",
            "summary": "火光瞬间引爆弥漫的毒气/瓦斯，剧烈冲击波重创敌方并清空了毒雾！",
        }
    if has_water and act_elec:
        return {
            "combo": "积水/血泊 + 电流 → 感电眩晕",
            "enemy_dmg": 5,
            "enemy_condition": "眩晕",
            "new_surface": "带电水域",
            "player_tag": "",
            "summary": "电流顺着地面水渍/血泊瞬间窜开，敌方惨遭电击并陷入【眩晕】！",
        }
    if has_water and act_ice:
        return {
            "combo": "积水 + 寒冰 → 结冰滑倒",
            "enemy_dmg": 4,
            "enemy_condition": "倒地",
            "new_surface": "滑溜冰面",
            "player_tag": "",
            "summary": "地面瞬间冻结成冰，敌方立足不稳重重摔倒陷入【倒地】！",
        }
    if has_fire and act_water:
        return {
            "combo": "火焰 + 水流 → 蒸汽云障",
            "enemy_dmg": 0,
            "enemy_condition": "目盲",
            "new_surface": "浓密蒸汽云",
            "player_tag": "隐匿",
            "summary": "水流扑灭烈焰激起漫天白雾，敌方视线受阻，你顺势获得【隐匿】优势！",
        }
    return None


def roll_passive_check(attrs: dict[str, int], skills: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Disco Elysium / BG3 passive skill check: silently rolls high-stat intuition before the turn."""
    if not attrs:
        return None
    # Pick best attribute (>= 3) with slight variety
    sorted_attrs = sorted(attrs.items(), key=lambda kv: int(kv[1]), reverse=True)
    top_pool = [kv for kv in sorted_attrs if int(kv[1]) >= 3][:3]
    if not top_pool:
        return None
    attr_name, attr_val = top_pool[secrets.randbelow(len(top_pool))]
    die = secrets.randbelow(100) + 1
    total = die + int(attr_val) * 5
    dc = 72
    if total < dc:
        return None
    return {
        "attr": attr_name,
        "attr_value": int(attr_val),
        "die": die,
        "total": total,
        "dc": dc,
        "label": f"👁️ [{attr_name}·被动成功 {total}≥{dc}]",
    }


def resolve_death_save(death_saves: dict[str, Any] | None) -> dict[str, Any]:
    """D&D 5e / BG3 Death Saving Throw state machine."""
    ds = dict(death_saves or {"active": True, "successes": 0, "failures": 0})
    die = secrets.randbelow(20) + 1
    revived = False
    stabilized = False
    dead = False
    if die == 20:
        revived = True
        ds = {"active": False, "successes": 0, "failures": 0}
        outcome = "自然 20！回光返照（恢复 1 生命，脱离濒死）"
    elif die == 1:
        ds["failures"] = min(3, int(ds.get("failures", 0)) + 2)
        outcome = "自然 1！大失败（+2 死亡失败）"
    elif die >= 10:
        ds["successes"] = min(3, int(ds.get("successes", 0)) + 1)
        outcome = f"掷出 {die}（≥10，+1 死亡豁免成功）"
    else:
        ds["failures"] = min(3, int(ds.get("failures", 0)) + 1)
        outcome = f"掷出 {die}（<10，+1 死亡豁免失败）"

    if not revived:
        if ds["successes"] >= 3:
            stabilized = True
            ds["active"] = False
            outcome += " → 伤势稳定！"
        elif ds["failures"] >= 3:
            dead = True
            ds["active"] = False
            outcome += " → 生命耗尽（濒死绝境）"

    return {
        "die": die,
        "death_saves": ds,
        "revived": revived,
        "stabilized": stabilized,
        "dead": dead,
        "outcome": outcome,
    }
