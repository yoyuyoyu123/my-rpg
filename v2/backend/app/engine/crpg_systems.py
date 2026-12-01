"""Wuji 2.0 Core CRPG Logic & Webnovel Payoff Engine.

Pure, deterministic, world-agnostic backend mechanics:
1. Equipment Real Stats & Traits (`equipped: true` -> check bonus, armor damage reduction, narrative traits).
2. World Time & Weather Hard Rules (Rain/Storm -> Wet surface; Night -> Stealth Advantage; Sandstorm/Fog -> Ranged Disadvantage).
3. Option Hard-Binding & Opposed Checks (`[话术]` / `[感知]` / `[力量]` deterministically triggers player check or NPC opposed roll).
4. Webnovel Payoff Amplifier (turns Crushing Wins / Criticals / Equipment Traits / Surface Combos into high-craft prose directives).
5. Book-Ready Markdown Novel Exporter.
"""
from __future__ import annotations

import re
import secrets
from typing import Any


# ---------------------------------------------------------------------------
# 1. Equipment Real Bonuses & Narrative Traits
# ---------------------------------------------------------------------------

def compute_equipment_bonuses(inventory: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute authoritative mechanical bonuses from all equipped items."""
    check_bonus = 0
    armor = 0
    traits: list[str] = []
    equipped_names: list[str] = []

    for it in (inventory or []):
        if not isinstance(it, dict) or not it.get("equipped"):
            continue
        name = str(it.get("name") or "").strip()
        cat = str(it.get("category") or "")
        desc = str(it.get("description") or "")
        blob = f"{name} {cat} {desc}"
        equipped_names.append(name)

        # Explicit fields if present
        if isinstance(it.get("check_bonus"), (int, float)):
            check_bonus += int(it["check_bonus"])
        elif any(k in blob for k in ("刀", "剑", "枪", "斧", "弓", "匕", "扳手", "武器", "铳", "杖", "刃", "棍")):
            check_bonus += 6
        elif any(k in blob for k in ("工具", "仪器", "探测", "望远", "撬", "秘籍", "护符", "芯片", "义眼", "罗盘")):
            check_bonus += 5
        else:
            check_bonus += 3

        if isinstance(it.get("armor"), (int, float)):
            armor += int(it["armor"])
        elif any(k in blob for k in ("甲", "盾", "防弹", "护腕", "外套", "风衣", "袍", "皮衣", "头盔", "防具", "战衣")):
            armor += 2

        if it.get("trait"):
            traits.append(str(it["trait"]))
        elif any(k in blob for k in ("枪", "铳", "弩", "狙", "弓")):
            traits.append(f"{name}[远程压制]")
        elif any(k in blob for k in ("刀", "剑", "刃", "斧", "扳手")):
            traits.append(f"{name}[破甲近战]")
        elif any(k in blob for k in ("甲", "盾", "防弹", "外套", "战衣")):
            traits.append(f"{name}[护甲减伤]")
        elif any(k in blob for k in ("电", "雷", "高压", "电池")):
            traits.append(f"{name}[导电冲击]")
        elif any(k in blob for k in ("火", "打火机", "燃油", "照明弹")):
            traits.append(f"{name}[引燃火源]")

    return {
        "check_bonus": max(0, check_bonus),
        "armor": max(0, armor),
        "traits": traits,
        "equipped_names": equipped_names,
    }


# ---------------------------------------------------------------------------
# 2. World Time & Weather Hard Rules
# ---------------------------------------------------------------------------

def evaluate_world_environment_rules(world_time: dict[str, Any] | None, player_input: str) -> dict[str, Any]:
    """Deterministic mechanical effects of current weather & time of day."""
    wt = world_time or {}
    period = str(wt.get("period") or "黄昏")
    weather = str(wt.get("weather") or "阴云")
    act = str(player_input or "")

    adv_reasons: list[str] = []
    disadv_reasons: list[str] = []
    auto_surfaces: list[str] = []

    is_stealth = any(k in act for k in ("潜行", "悄悄", "摸近", "暗中", "偷", "藏", "隐匿", "绕后", "暗杀"))
    is_ranged = any(k in act for k in ("射", "瞄准", "开枪", "远程", "狙", "投掷", "弓", "弩"))

    if weather in ("雷暴", "酸雨", "大雨", "暴雨"):
        auto_surfaces.append("积水潮湿")
        if is_ranged:
            disadv_reasons.append(f"{weather}视线受阻")
    if weather in ("沙暴", "浓雾"):
        if is_ranged:
            disadv_reasons.append(f"{weather}视野极差")
        if is_stealth:
            adv_reasons.append(f"{weather}天然掩护")
    if period == "深夜":
        if is_stealth:
            adv_reasons.append("深夜夜色掩护")
    if weather == "寒雪" and any(k in act for k in ("追", "跑", "攀爬", "跳跃", "闪避")):
        disadv_reasons.append("寒雪路滑")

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
        "auto_surfaces": auto_surfaces,
    }


# ---------------------------------------------------------------------------
# 3. Option Hard-Binding (`[感知]` / `[话术]` / `[力量]`) & Opposed Rolls
# ---------------------------------------------------------------------------

TAG_SYNONYMS: dict[str, tuple[str, ...]] = {
    "话术": ("魅力", "社交", "口才", "交涉", "气质", "智识"),
    "威吓": ("魅力", "体魄", "意志", "力量"),
    "游说": ("魅力", "智识", "感知"),
    "欺瞒": ("魅力", "灵巧", "智识"),
    "感知": ("感知", "洞察", "直觉", "智识"),
    "侦查": ("感知", "智识", "灵巧"),
    "洞察": ("感知", "智识", "意志"),
    "力量": ("体魄", "力量", "武力", "体质"),
    "体魄": ("体魄", "力量", "体质"),
    "潜行": ("灵巧", "敏捷", "身法", "感知"),
    "敏捷": ("灵巧", "敏捷", "身法"),
    "灵巧": ("灵巧", "敏捷", "巧手"),
    "巧手": ("灵巧", "敏捷", "智识"),
    "智识": ("智识", "智力", "学识", "感知"),
    "推理": ("智识", "感知"),
    "意志": ("意志", "定力", "精神"),
}

OPPOSED_TAGS = {"话术", "威吓", "游说", "欺瞒", "潜行", "力量", "搏斗", "抢夺", "洞察"}


def parse_option_check_intent(
    player_input: str,
    attrs: dict[str, int],
    npcs: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Detect BG3-style bracketed check tags like `[话术]` or `[感知 DC65]` in player input."""
    text = str(player_input or "").strip()
    m = re.search(r"[\[【]\s*([^\s\]】0-9]{2,6})(?:\s*(?:DC|难度)?\s*(\d{1,3}))?\s*[\]】]", text, re.I)
    if not m:
        return None
    raw_tag = m.group(1).strip()
    explicit_dc = int(m.group(2)) if m.group(2) else None

    # Resolve tag to an existing character attribute
    chosen_attr = raw_tag if raw_tag in attrs else ""
    if not chosen_attr:
        for cand in TAG_SYNONYMS.get(raw_tag, ()):
            if cand in attrs:
                chosen_attr = cand
                break
    if not chosen_attr:
        # Also allow direct substring match against session attrs
        for k in attrs:
            if k in raw_tag or raw_tag in k:
                chosen_attr = k
                break
    if not chosen_attr and attrs:
        chosen_attr = next(iter(attrs.keys()))

    # Check if an NPC is mentioned or present for an Opposed Check
    opposed_npc = None
    if raw_tag in OPPOSED_TAGS and npcs:
        for n in npcs:
            if n.get("name") and n["name"] in text:
                opposed_npc = n
                break
        if not opposed_npc and raw_tag in ("话术", "威吓", "游说", "欺瞒", "洞察"):
            opposed_npc = npcs[0]

    return {
        "tag": raw_tag,
        "attr": chosen_attr,
        "dc": explicit_dc or 60,
        "opposed_npc": opposed_npc,
        "action": f"{raw_tag}检定",
    }


def attach_opposed_npc_roll(
    player_check: dict[str, Any],
    npc: dict[str, Any],
    ruleset_id: str,
) -> dict[str, Any]:
    """Run an authoritative NPC opposed roll against the player's check."""
    chk = dict(player_check)
    npc_name = str(npc.get("name") or "对手")
    att = int(npc.get("attitude") or 0)
    # Hostile NPCs resist harder (+10 / +2)
    resist_mod = 4 if att <= -2 else (3 if att < 2 else 2)

    if ruleset_id in ("dnd5e", "pf2e"):
        npc_die = secrets.randbelow(20) + 1
        npc_total = npc_die + resist_mod
        margin = int(chk["total"]) - npc_total
        crushing = margin >= 8 or chk.get("outcome") == "大成功"
    elif ruleset_id == "pbta":
        npc_die = secrets.randbelow(6) + secrets.randbelow(6) + 2
        npc_total = npc_die + max(0, resist_mod - 2)
        margin = int(chk["total"]) - npc_total
        crushing = margin >= 4
    elif ruleset_id == "coc7e":
        # Roll-under: lower is better; compare degree or margin
        npc_die = secrets.randbelow(100) + 1
        npc_target = 45 + resist_mod * 5
        npc_margin = npc_target - npc_die
        ply_margin = int(chk["dc"]) - int(chk["die"])
        npc_total = npc_die
        margin = ply_margin - npc_margin
        crushing = margin >= 25 or chk.get("outcome") in ("大成功", "极难成功")
    else:
        npc_die = secrets.randbelow(100) + 1
        npc_total = npc_die + resist_mod * 5
        margin = int(chk["total"]) - npc_total
        crushing = margin >= 25 or chk.get("outcome") == "大成功"

    won = margin >= 0
    chk["opposed"] = {
        "npc_name": npc_name,
        "npc_die": npc_die,
        "npc_total": npc_total,
        "margin": margin,
        "won": won,
        "crushing": crushing,
    }
    chk["success"] = won
    if won:
        chk["outcome"] = f"对抗碾压胜({npc_name})" if crushing else f"对抗胜出({npc_name})"
    else:
        chk["outcome"] = f"对抗受挫({npc_name})"
    return chk


# ---------------------------------------------------------------------------
# 4. Webnovel Payoff Amplifier (Hardcore Math -> Peak Prose Payoff)
# ---------------------------------------------------------------------------

def build_payoff_directive(
    *,
    check: dict[str, Any] | None,
    equip_info: dict[str, Any],
    surface_combo: dict[str, Any] | None,
    encounter_zone: str = "",
) -> str:
    """Translates authoritative mechanical events into high-impact webnovel craft directives."""
    lines: list[str] = []
    if equip_info.get("traits"):
        lines.append(f"【已穿戴装备词条】{'、'.join(equip_info['traits'])}（若行动用到装备，顺手写出其凌厉质感与效果）。")
    if encounter_zone:
        lines.append(f"【当前战场站位】{encounter_zone}（写清距离感与地形压制）。")

    if check:
        opp = check.get("opposed")
        outcome = str(check.get("outcome") or "")
        is_crushing = bool(
            (opp and opp.get("crushing"))
            or any(k in outcome for k in ("大成功", "完全成功", "华丽成功", "极难成功", "爆骰大成功", "碾压"))
        )
        is_fumble = any(k in outcome for k in ("大失败", "惨败", "反爆大失败", "兽性大失败"))
        if is_crushing:
            lines.append(
                "【🔥 网文高光爽点触发——碾压/大成功！】"
                "务必用 1–2 句短镜头写出「反差打脸」与「侧面衬托」：对手的错愕失算、旁观者的倒吸冷气或眼神骤变，以及主角动作干脆利落的压场感！"
            )
        elif is_fumble:
            lines.append(
                "【⚡ 绝境张力触发——大失败！】"
                "绝不写成无聊的「没成功、什么也没发生」！必须立刻制造意想不到的险情、装备异动或强敌逼近，同时在危机缝隙里埋下一线反杀线索！"
            )
    if surface_combo:
        lines.append(f"【🔥 战场元素连锁高光】重点渲染「{surface_combo['combo']}」的视觉与声效冲击，写出敌人措手不及的狼狈反应！")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 5. Book-Ready Markdown Novel Exporter
# ---------------------------------------------------------------------------

def format_novel_markdown(bundle: dict[str, Any]) -> str:
    """Export a session into a clean, readable webnovel-formatted Markdown book."""
    state = bundle.get("state") or {}
    prof = state.get("profile") or {}
    turns = bundle.get("turns") or []
    lines: list[str] = [
        f"# {bundle.get('title') or '无界物语'}",
        "",
        f"> **世界观**：{bundle.get('world_name', '')}  ",
        f"> **主角**：{state.get('name', '')}（{state.get('identity', '')}）· Lv.{state.get('level', 1)} · {prof.get('alignment', '中立善良')}  ",
        f"> **当前位置**：{state.get('location', '')} · 共 {len(turns)} 幕",
        "",
        "---",
        "",
    ]

    for idx, t in enumerate(turns):
        lines.append(f"## 第 {idx + 1} 幕")
        if idx > 0 and t.get("player_input"):
            prefix = "🔮 意念" if t.get("mode") == "intent" else "▸ 行动"
            lines.append(f"> **{prefix}**：{t['player_input']}")
            lines.append("")
        ev = t.get("event") or {}
        if ev.get("passive_check"):
            lines.append(f"*{ev['passive_check'].get('label', '')}*")
            lines.append("")
        if ev.get("check"):
            c = ev["check"]
            opp = c.get("opposed")
            if opp:
                lines.append(
                    f"*🎲 对抗检定「{c.get('action')}」：{c.get('total')} vs {opp.get('npc_name')}({opp.get('npc_total')}) → **{c.get('outcome')}***"
                )
            else:
                lines.append(
                    f"*🎲 检定「{c.get('action')}」：{c.get('total')} / 目标 {c.get('dc')} → **{c.get('outcome')}***"
                )
            lines.append("")
        lines.append(str(t.get("narrative") or "").strip())
        lines.append("")
        if t.get("deltas"):
            lines.append(f"<sub>本幕出入：{' · '.join(t['deltas'])}</sub>")
            lines.append("")
        lines.append("---")
        lines.append("")

    chron = state.get("chronicle") or []
    if chron:
        lines.append("## 📜 重大因果编年史")
        for c in chron:
            lines.append(f"- {c}")
        lines.append("")

    chapters = state.get("chapters") or []
    if chapters:
        lines.append("## 📚 卷宗分章摘要")
        for ch in chapters:
            lines.append(f"- **{ch.get('title', '')}**（{ch.get('turn_range', '')}）：{ch.get('summary', '')}")
        lines.append("")

    return "\n".join(lines)
