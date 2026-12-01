"""Adaptive Semantic Lexicon — Fixed Universal Protocol, 100% Script-Generated Vocabulary.

The engine defines ONLY the 10-slot semantic protocol (`LEXICON_KEYS`).
Every campaign/script dynamically generates its own bespoke in-world terminology via LLM
(cached in `intent["lexicon"]` so it only runs once per campaign), with keyword fallback if offline.
"""
from __future__ import annotations

import json
import re
from typing import Any

from app.llm import llm_client

LEXICON_KEYS = (
    "groups_label",
    "attention_label",
    "fame_label",
    "aura_label",
    "trust_label",
    "haven_label",
    "ambient_label",
    "calendar_label",
    "economy_label",
    "facility_examples",
)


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


async def generate_world_lexicon(
    intent: dict[str, Any] | None,
    state: dict[str, Any] | None = None,
    provider: str | None = None,
) -> dict[str, str]:
    """Dynamically synthesize all 10 world-engine UI/rule labels for this exact script & world."""
    it = intent or {}
    st = state or {}
    fallback = resolve_world_lexicon(it)
    wname = str(it.get("world_name") or "未知世界")
    tags = "、".join(it.get("selected_tags") or [])
    brief = str(it.get("custom_brief") or "")
    hook = str(it.get("opening_hook") or "")
    identity = str(st.get("identity") or "")

    prompt = f"""你是游戏世界观词表设计师。我们的底层世界引擎有 9 个通用机制槽位，但**绝不把名字写死**——请严格根据以下剧本的世界观、题材、氛围与主角身份，为每个槽位起最贴切、最不出戏的简短中文名（2–8字）：

【世界名】{wname}
【核心标签】{tags or '无'}
【自定义设定】{brief or '无'}
【主角身份】{identity or '旅者'}
【开局语境】{hook[:120] or '无'}

例如：
- 如果是「海边治愈咖啡馆」，attention_label 可叫「街坊热度」，haven_label 可叫「海边小店」，facility_examples 可写「手冲吧台/露天藤椅/甜品柜」；
- 如果是「娱乐圈」，attention_label 可叫「热搜关注度」，haven_label 可叫「个人工作室」，economy_label 可叫「商业报价」；
- 如果是「星际歌剧」，groups_label 可叫「星域阵营」，haven_label 可叫「旗舰/空间站」，ambient_label 可叫「亚空间潮汐」。

只输出合法 JSON：
{{"groups_label":"组织/圈子/势力叫法","attention_label":"受关注/热度/风波叫法","fame_label":"正向知名度叫法(2-4字)","aura_label":"气场/存在感/威慑叫法(2-4字)","trust_label":"信赖/靠谱/信用叫法(2-4字)","haven_label":"主角专属空间/据点/小店叫法","ambient_label":"大环境/季节/生态氛围叫法","calendar_label":"重要日程/节庆/倒计时叫法","economy_label":"行情/景气/物价叫法","facility_examples":"3个贴合该世界的设施名，用/分隔"}}"""

    try:
        raw = await llm_client.complete(
            [{"role": "user", "content": prompt}],
            provider=provider,
            temperature=0.7,
            max_tokens=420,
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, dict):
            out = dict(fallback)
            out["theme_kind"] = "generated"
            for k in LEXICON_KEYS:
                val = str(parsed.get(k) or "").strip()
                if val:
                    out[k] = val[:24] if k != "facility_examples" else val[:40]
            return out
    except Exception:
        pass
    return fallback


def resolve_world_lexicon(intent: dict[str, Any] | None) -> dict[str, str]:
    """Returns persisted script-generated lexicon if present, otherwise a clean genre fallback."""
    it = intent or {}
    saved = it.get("lexicon")
    if isinstance(saved, dict) and saved.get("fame_label"):
        return saved
    wid = str(it.get("world_id") or "")
    wname = str(it.get("world_name") or "")
    tags = " ".join(it.get("selected_tags") or [])
    ns = " ".join(str(v) for v in (it.get("narrative_structure") or {}).values())
    brief = str(it.get("custom_brief") or "")
    blob = f"{wid} {wname} {tags} {ns} {brief}"

    if any(k in blob for k in ("温馨", "日常", "治愈", "种田", "校园", "恋爱", "经营", "咖啡", "美食", "甜宠", "轻松", "合家欢", "青春")):
        return {
            "theme_kind": "cozy",
            "groups_label": "社团与圈子",
            "attention_label": "话题热度",
            "fame_label": "人气",
            "aura_label": "魅力气场",
            "trust_label": "靠谱度",
            "haven_label": "温馨据点/小店",
            "ambient_label": "季节与社区氛围",
            "calendar_label": "生活日程与节日",
            "economy_label": "集市景气",
            "facility_examples": "烘焙炉/露天花园/书架",
        }
    return {
        "theme_kind": "default",
        "groups_label": "各方势力与圈子",
        "attention_label": "区域关注度",
        "fame_label": "名望",
        "aura_label": "气场",
        "trust_label": "信用",
        "haven_label": "专属据点",
        "ambient_label": "大环境氛围",
        "calendar_label": "世界日程",
        "economy_label": "当地行情",
        "facility_examples": "工作台/储藏室/休息区",
    }
