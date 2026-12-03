"""Wuji 2.0 Bridge to Proven 1.0 Domain Assets (Single-Source, Zero-Conflict).

Ports the highest-value, battle-tested 1.0 assets cleanly into v2:
  1. World-native STATE_SCHEMAS (authentic attrs & resources per world)
  2. 9-Axis Orthogonal Recipe Sampler built over ALL 551 works in research_db.json
     (fixes 1.0 build_tag_pools.py bug that dropped all 187 manga works!)
  3. 9-tier TONE_DEFS + 4-tier RATING_DIRECTIVES (清水向/普通向/成熟向/不设限)
  4. 17 World/Preset Identity Expansions (loaded cleanly from 1.0 rules.py)
  5. Compact NPC_KNOWLEDGE_RULE (strict per-NPC knowledge boundary)
"""
from __future__ import annotations

import hashlib
import importlib.util
from functools import lru_cache
from typing import Any

from app.config import REPO_ROOT
from app.research_loader import load_research_works

# 1. World-native attribute & resource schemas (from 1.0 domain/decks.py)
WORLD_STATE_SCHEMAS: dict[str, dict[str, Any]] = {
    "wuxia": {
        "attrs": ["膂力", "悟性", "福缘", "魅力"],
        "res": {"气血": 20, "内力": 10},
        "currency": "银两",
        "currency_amt": 20,
    },
    "xianxia": {
        "attrs": ["根骨", "悟性", "福缘", "魅力"],
        "res": {"气血": 20, "灵力": 10},
        "currency": "灵石",
        "currency_amt": 15,
    },
    "history": {
        "attrs": ["机敏", "学识", "人情", "魅力"],
        "res": {"精神": 20, "体力": 10},
        "currency": "铜钱",
        "currency_amt": 100,
    },
    "fantasy": {
        "attrs": ["力量", "敏捷", "智力", "魅力"],
        "res": {"生命": 20, "魔力": 10},
        "currency": "金币",
        "currency_amt": 20,
    },
    "modernlife": {
        "attrs": ["体魄", "才智", "情商", "魅力"],
        "res": {"精力": 20, "心情": 10},
        "currency": "存款",
        "currency_amt": 500,
    },
    "occult": {
        "attrs": ["力量", "智力", "控制", "魅力"],
        "res": {"生命": 20, "异能值": 10},
        "currency": "现金",
        "currency_amt": 200,
    },
    "cyber": {
        "attrs": ["膂力", "智力", "反应", "魅力"],
        "res": {"生命": 20, "神经值": 10},
        "currency": "信用点",
        "currency_amt": 50,
    },
    "space": {
        "attrs": ["力量", "敏捷", "智力", "魅力"],
        "res": {"生命": 20, "精力": 10},
        "currency": "星际积分",
        "currency_amt": 50,
    },
    "apocalypse": {
        "attrs": ["力量", "敏捷", "医疗", "领导"],
        "res": {"生命": 20, "体力": 10},
        "currency": "物资点",
        "currency_amt": 30,
    },
    "horror": {
        "attrs": ["学识", "感知", "意志", "魅力"],
        "res": {"生命": 20, "理智": 60},
        "currency": "资金",
        "currency_amt": 50,
    },
    "__custom__": {
        "attrs": ["体魄", "灵巧", "心智", "社交"],
        "res": {"生命": 20, "精力": 10},
        "currency": "货币",
        "currency_amt": 20,
    },
}

# 2. 9-tier fine-grained tone definitions (from 1.0 TONE_DEFS)
TONE_DEFS: dict[str, str] = {
    "欢乐搞笑": "轻松活泼，笑点来自人物与处境；普通困难绝不升级成黑幕阴谋。",
    "爽快热血": "目标清楚、反馈直接，优势与成果及时兑现，不用误解和隐瞒拖延。",
    "温馨日常": "重点是人与人之间的暖意、烟火气和具体生活，小冲突通过相处自然化解。",
    "市井烟火": "关注营生、人情、物价、行业和日常选择，矛盾来自真实生活本身。",
    "荒诞喜剧": "世界运行方式带有荒诞趣味，但人物动机仍具体可爱。",
    "严肃正剧": "认真但不故意阴暗，原因、利益和风险透明，冲突正面展开。",
    "冷峻现实": "困难真实且有重量，但因果和人物立场可理解，不靠万能阴谋维持压力。",
    "黑色悬疑": "真相需要主动调查，悬念必须有可追溯证据；普通人只知道自己能知道的事。",
}

# 3. 4-tier narrative maturity / rating directives (restored from 1.0 rating axis)
RATING_DIRECTIVES: dict[str, str] = {
    "清水向": "【叙事尺度：清水向】整体明快健康，聚焦冒险、成长、友情与温暖互动，避免血腥暴力与露骨描写。",
    "普通向": "【叙事尺度：普通向】允许写实的战斗冲突、轻微俏皮打趣与自然情感升温，把握分寸不过度血腥或露骨。",
    "成熟向": "【叙事尺度：成熟向】允许成人化的道德灰度、激烈战斗、直白的情感拉扯、暧昧调情与贴近成人轻小说/网文的成熟互动，保持文学美感与人物主体性。",
    "不设限": "【叙事尺度：自由不设限】充分尊重玩家引导的氛围与互动方向（无论是轻松搞笑、暧昧发糖、俏皮福利还是硬核残酷），顺着剧情自然生动地演活，不刻意说教或泼冷水。",
}

# 4. Compact NPC Knowledge Isolation Rule (distilled from 1.0 NPC_KNOWLEDGE_RULES)
NPC_KNOWLEDGE_RULE = (
    "【NPC信息隔离铁律】系统面板、前世记忆、穿越者身份和主角未说出口的内心想法，"
    "NPC 永远不会自动知道！普通人看到怪异举止最多当你是外地人或记性不好，严禁未卜先知；"
    "一名 NPC 知道的事也不会自动同步给其他 NPC。"
)

# 5. Orthogonal 9-Axis Recipe Sampler (uses ALL 551 works including all 187 manga!)
AXIS_ORDER = [
    ("conflict_source", "冲突来源"),
    ("story_engine", "故事发动机"),
    ("growth_mode", "成长方式"),
    ("relationship", "关系结构"),
    ("information_structure", "信息结构"),
    ("pacing", "节奏"),
    ("cn_web_trope", "网文母题"),
    ("jp_web_trope", "日轻母题"),
    ("manga_form", "叙事形式"),
]
REALIST_WORLDS = {"history", "modernlife"}
WORLD_FRAME_ANCHORS: dict[str, set[str]] = {
    "wuxia": {"武侠江湖", "古代江湖", "历史架空"},
    "xianxia": {"东方玄幻", "古典仙侠", "现代修仙", "凡俗仙侠", "民俗志怪", "香火神道"},
    "fantasy": {"西式奇幻", "西幻冒险", "剑与魔法", "日式异世界", "地下城迷宫", "低魔奇幻", "高魔奇幻", "异世界奇幻", "学院奇幻", "黑暗奇幻"},
    "history": {"历史架空", "古代市井", "市井年代", "朝堂权谋", "年代生活"},
    "modernlife": {"现代都市", "校园生活", "职场行业", "市井年代", "美食日常"},
    "occult": {"都市异能", "现代异闻", "规则怪谈", "超自然调查", "推理悬疑"},
    "cyber": {"赛博朋克", "赛博都市", "近未来科幻"},
    "space": {"星际科幻", "太空歌剧", "星际殖民地"},
    "apocalypse": {"末日废土", "灾变求生", "规则求生"},
    "horror": {"克苏鲁恐惧", "民俗恐怖", "规则怪谈", "诡秘悬疑"},
}


def get_world_state_schema(world_id: str) -> dict[str, Any]:
    return WORLD_STATE_SCHEMAS.get(world_id) or WORLD_STATE_SCHEMAS["__custom__"]


@lru_cache(maxsize=1)
def _load_v1_expansions() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    rules_path = REPO_ROOT / "backend" / "app" / "domain" / "rules.py"
    if not rules_path.exists():
        return {}, {}, {}
    try:
        spec = importlib.util.spec_from_file_location("v1_domain_rules", str(rules_path))
        if not spec or not spec.loader:
            return {}, {}, {}
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return (
            dict(getattr(mod, "WORLD_EXPANSIONS", {}) or {}),
            dict(getattr(mod, "WORLD_EXPANSION_KEYS", {}) or {}),
            dict(getattr(mod, "PRESET_EXPANSION_KEYS", {}) or {}),
        )
    except Exception:
        return {}, {}, {}


def get_world_expansion(world_id: str, preset_id: str = "") -> str:
    """Returns the single matching 1.0 identity expansion pack for this world/preset (zero bloat)."""
    exps, wmap, pmap = _load_v1_expansions()
    key = pmap.get(preset_id) or wmap.get(world_id) or ""
    return exps.get(key, "")


@lru_cache(maxsize=16)
def _build_world_axis_pools(world_id: str) -> dict[str, list[str]]:
    """Builds orthogonal per-axis tag pools from ALL 551 works (including all 187 manga)."""
    works = load_research_works()
    anchors = WORLD_FRAME_ANCHORS.get(world_id) or set()
    counts: dict[str, dict[str, int]] = {ax: {} for ax, _ in AXIS_ORDER}
    for w in works:
        by_cat = w.get("canonical_tags_by_category") or {}
        frames = set(by_cat.get("world_frame") or [])
        matched = (not anchors) or bool(frames & anchors)
        for ax, _ in AXIS_ORDER:
            if world_id in REALIST_WORLDS and ax in ("cn_web_trope", "jp_web_trope", "manga_form"):
                continue
            if not matched and ax in ("story_engine", "cn_web_trope", "jp_web_trope", "manga_form"):
                continue
            for tag in (by_cat.get(ax) or []):
                counts[ax][tag] = counts[ax].get(tag, 0) + 1
    out: dict[str, list[str]] = {}
    for ax, _ in AXIS_ORDER:
        min_ev = 3 if world_id in REALIST_WORLDS else 2
        surviving = [t for t, c in sorted(counts[ax].items(), key=lambda kv: (-kv[1], kv[0])) if c >= min_ev]
        if not surviving and ax == "manga_form" and world_id not in REALIST_WORLDS:
            # Manga narrative forms (e.g., 章节单元剧/高密度对白/长线群像) are cross-genre craft forms
            global_c: dict[str, int] = {}
            for w in works:
                for tag in ((w.get("canonical_tags_by_category") or {}).get("manga_form") or []):
                    global_c[tag] = global_c.get(tag, 0) + 1
            surviving = [t for t, c in sorted(global_c.items(), key=lambda kv: (-kv[1], kv[0])) if c >= 2]
        if surviving:
            out[ax] = surviving
    return out


def sample_orthogonal_recipe(
    *,
    world_id: str,
    seed_text: str,
    user_structure: dict[str, str] | None = None,
    tone: str = "",
) -> dict[str, str]:
    """Deterministically picks AT MOST 1 non-conflicting tag per orthogonal axis.

    Player-chosen structure fields always override random picks.
    For lighthearted/cozy tones, automatically filters out grim/mystery conflict tags.
    """
    pools = _build_world_axis_pools(world_id)
    user_map = user_structure or {}
    # Map v2 narrative_structure keys to 1.0 orthogonal axis IDs
    user_overrides = {
        "conflict_source": user_map.get("conflict_source", ""),
        "story_engine": user_map.get("story_engine", ""),
        "growth_mode": user_map.get("growth_mode", ""),
        "relationship": user_map.get("relationship", ""),
        "information_structure": user_map.get("info_structure", ""),
    }
    is_light = any(k in tone for k in ("欢乐", "搞笑", "温馨", "日常", "市井", "爽快"))
    grim_words = ("悬疑", "阴谋", "暗黑", "恐怖", "生死", "逃亡", "谍报", "压抑", "复仇")

    recipe: dict[str, str] = {}
    for ax, label in AXIS_ORDER:
        ov = str(user_overrides.get(ax) or "").strip()
        if ov and ov != "随机":
            recipe[label] = ov
            continue
        candidates = list(pools.get(ax) or [])
        if is_light:
            filtered = [t for t in candidates if not any(gw in t for gw in grim_words)]
            if filtered:
                candidates = filtered
        if not candidates:
            continue
        h = int(hashlib.sha256(f"{world_id}|{seed_text}|{ax}".encode("utf-8")).hexdigest()[:8], 16)
        recipe[label] = candidates[h % len(candidates)]
    return recipe
