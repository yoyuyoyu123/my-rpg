"""Server-side Turn Orchestrator — runs the full 3-layer loop and streams SSE events to the frontend."""
from __future__ import annotations

import json
import time
from typing import Any, AsyncIterator

from app.db import dumps, get_conn, loads, utcnow_iso
from app.engine.adjudicator import adjudicate_turn, apply_event_mutations
from app.engine.phase2_systems import summarize_chapter
from app.engine.story_fsm import apply_fsm_post_turn, pre_turn_fsm
from app.engine.world_sim import apply_world_pulse, pop_due_consequences, tick_living_world
from app.engine.writer import build_writer_messages, split_narrative_and_options, stream_prose


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _load_session_bundle(session_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        turns = [
            {
                "turn_no": t["turn_no"],
                "mode": t["mode"],
                "player_input": t["player_input"],
                "event": loads(t["event_json"], {}),
                "narrative": t["narrative"],
                "options": loads(t["options_json"], []),
                "deltas": loads(t["deltas_json"], []),
                "created_at": t["created_at"],
            }
            for t in conn.execute(
                "SELECT * FROM turns WHERE session_id = ? ORDER BY turn_no ASC", (session_id,)
            ).fetchall()
        ]
        npcs = [
            {
                "id": n["id"],
                "name": n["name"],
                "role": n["role"],
                "speaking_style": n["speaking_style"],
                "micro_status": n["micro_status"],
                "attitude": n["attitude"],
                "lock_level": n["lock_level"],
                "knows": loads(n["knows_json"], []),
                "memoir": n["memoir"],
                "updated_turn": n["updated_turn"],
            }
            for n in conn.execute(
                "SELECT * FROM npcs WHERE session_id = ? ORDER BY updated_turn DESC", (session_id,)
            ).fetchall()
        ]
    return {
        "id": row["id"],
        "title": row["title"],
        "world_id": row["world_id"],
        "world_name": row["world_name"],
        "pace": row["pace"],
        "narrative_style": row["narrative_style"],
        "turn_no": row["turn_no"],
        "intent": loads(row["intent_json"], {}),
        "state": loads(row["state_json"], {}),
        "clocks": loads(row["clocks_json"], []),
        "turns": turns,
        "npcs": npcs,
    }


async def run_turn_stream(
    *,
    session_id: str,
    player_input: str,
    mode: str = "action",
    style: str | None = None,
    temperature: float | None = None,
    enable_checks: bool = True,
    pacing_speed: str = "fast",
    provider: str | None = None,
    model: str | None = None,
) -> AsyncIterator[str]:
    t_start = time.perf_counter()
    bundle = _load_session_bundle(session_id)
    if not bundle:
        yield _sse("error", {"message": "会话不存在"})
        return

    next_turn = 0 if len(bundle["turns"]) == 0 else (bundle["turn_no"] + 1)
    chosen_style = style or bundle["narrative_style"] or "webnovel"
    intent = bundle["intent"]
    state = bundle["state"]
    npcs = bundle["npcs"]
    clocks = bundle["clocks"]
    recent_history = bundle["turns"][-25:]

    try:
        # Deterministic World-Adaptive Story FSM (Phase + PivotBreaker + RewardPity + NpcGate)
        fsm_ctx = pre_turn_fsm(
            state=state,
            intent=intent,
            npcs=npcs,
            player_input=player_input,
            turn_no=next_turn,
            pacing_speed=pacing_speed,
        )
        state["_fsm_ctx"] = fsm_ctx
        # Physical Pivot Breaker: cut rejected old turns from short-term context so LLM cannot re-inject them!
        if fsm_ctx["cut_before_turn"] >= 0:
            recent_history = [h for h in recent_history if int(h.get("turn_no") or 0) >= fsm_ctx["cut_before_turn"]]

        # Layer 0b: Check Delayed Consequence Queue (timed player-caused ripples due this turn!)
        due_ripples = pop_due_consequences(state, next_turn) if next_turn > 0 else []
        if due_ripples:
            state["_due_ripples_now"] = due_ripples

        # Layer 2: Event Adjudication & Programmatic Rules
        t_adj0 = time.perf_counter()
        if next_turn > 0:
            yield _sse("stage", {"stage": "adjudicating", "label": "裁定事件与检定…"})
        event = await adjudicate_turn(
            player_input=player_input,
            mode=mode,
            turn_no=next_turn,
            intent=intent,
            state=state,
            npcs=npcs,
            clocks=clocks,
            recent_history=recent_history,
            enable_checks=enable_checks,
            pacing_speed=pacing_speed,
            provider=provider,
            model=model,
        )
        adj_ms = int((time.perf_counter() - t_adj0) * 1000)

        # Auto-grant CRPG XP (on success OR PbtA 6- Mark XP!) & CoC Skill Improvement Tick
        muts = event.get("mutations") or {}
        muts["_ruleset_id"] = str(intent.get("ruleset_id") or "wuji_hybrid")
        mech_cfg = intent.get("mechanics") or {}
        muts["_post_combat_loot"] = mech_cfg.get("post_combat_loot", True)
        if event.get("check"):
            if event["check"].get("success"):
                chk_xp = 25 if event["check"].get("outcome") in ("大成功", "完全成功 (10+)", "华丽成功 (+免费优势)", "爆骰大成功!") else 15
                muts["_auto_xp"] = int(muts.get("_auto_xp") or 0) + chk_xp
                if event["check"].get("skill"):
                    muts["_tick_skill"] = event["check"]["skill"]
            elif int(event["check"].get("mark_xp") or 0) > 0:
                muts["_auto_xp"] = int(muts.get("_auto_xp") or 0) + int(event["check"]["mark_xp"])

        # NpcGateFSM physical enforcement: drop unsolicited brand-new NPC spawns during SOLO_EXPLORE!
        if not fsm_ctx["allow_new_npc"] and muts.get("npcs_update"):
            existing_names = {n.get("name") for n in npcs}
            muts["npcs_update"] = [
                nu for nu in (muts.get("npcs_update") or [])
                if isinstance(nu, dict) and nu.get("name") in existing_names
            ]

        # Apply authoritative mutations BEFORE writing prose so writer narrates verified truth
        new_state, new_npcs, new_clocks, deltas = apply_event_mutations(
            state, npcs, clocks, muts, next_turn
        )
        new_state.pop("_due_ripples_now", None)
        # RewardPityFSM + Potential P(t) + Tension PID + Jaccard Anti-Repeat
        apply_fsm_post_turn(
            state=new_state,
            intent=intent,
            muts=muts,
            fsm_ctx=fsm_ctx,
            deltas=deltas,
            turn_no=next_turn,
            event_summary=str(event.get("event_summary") or ""),
            emotional_beat=str(event.get("emotional_beat") or ""),
        )
        new_state["_fsm_ctx"] = fsm_ctx
        event["fsm_phase"] = fsm_ctx["phase"]
        event["fsm_phase_label"] = fsm_ctx["phase_label"]
        mig_ctx = fsm_ctx.get("migration") or {}
        if mig_ctx.get("active"):
            event["migration_phase"] = mig_ctx.get("phase")
            if mig_ctx.get("just_landed"):
                deltas.append(f"🌀 跨界抵达：📍 {new_state.get('location', '')}")
        if fsm_ctx.get("pivot_triggered"):
            deltas.append("✂️ 已切换新线（旧线索已熔断）")
        if due_ripples:
            for r in due_ripples:
                deltas.append(f"⚡ 因果回响：{r.get('effect', '')[:28]}")
            event["triggered_ripples"] = due_ripples
        if event.get("check"):
            new_state["last_check"] = event["check"]
            yield _sse("check", event["check"])

        # Layer 3: Streaming Prose
        yield _sse("stage", {"stage": "writing", "label": "叙事生成中…"})
        msgs = build_writer_messages(
            intent=intent,
            state=new_state,
            npcs=new_npcs,
            event=event,
            recent_history=recent_history,
            player_input=player_input,
            style=chosen_style,
            turn_no=next_turn,
            pacing_speed=pacing_speed,
        )

        t_w0 = time.perf_counter()
        chunks: list[str] = []
        async for delta in stream_prose(msgs, provider=provider, model=model, temperature=temperature):
            chunks.append(delta)
            yield _sse("delta", {"text": delta})
        write_ms = int((time.perf_counter() - t_w0) * 1000)
        total_ms = int((time.perf_counter() - t_start) * 1000)

        full_text = "".join(chunks)
        new_state.pop("_fsm_ctx", None)
        state.pop("_fsm_ctx", None)
        narrative, options = split_narrative_and_options(full_text, event.get("suggested_options"), new_state, new_npcs)
        # Determine where options came from for 2.0 Debugger telemetry
        raw_has_opts = ("选项" in full_text[-400:]) or bool(
            event.get("suggested_options") and options != event.get("suggested_options")[:4]
        )
        opts_source = (
            "writer"
            if raw_has_opts and options
            else ("adjudicator_fallback" if event.get("suggested_options") else "default_fallback")
        )
        event["metrics"] = {
            "adjudicate_ms": adj_ms,
            "write_ms": write_ms,
            "total_ms": total_ms,
            "prompt_chars": sum(len(m.get("content", "")) for m in msgs),
            "est_tokens": int(sum(len(m.get("content", "")) for m in msgs) * 0.65),
            "output_chars": len(full_text),
            "options_count": len(options),
            "options_source": opts_source,
            "provider": provider or "default",
            "style": chosen_style,
            "temperature": temperature,
        }
        dbg = event.setdefault("debug", {})
        dbg["writer_system_prompt"] = (msgs[0]["content"] if msgs else "")[:3500]
        dbg["writer_last_user"] = (msgs[-1]["content"] if msgs else "")[:2500]
        dbg["pins_count"] = len(intent.get("pins") or [])
        dbg["lorebook_total"] = len(intent.get("lorebook") or [])
        dbg["history_messages"] = max(0, len(msgs) - 2)
        now = utcnow_iso()

        # Automatic background Chapter Summarizer (adaptive interval, 0 = disabled)
        auto_iv = int((intent.get("mechanics") or {}).get("auto_chapter_interval", 10) or 0)
        if auto_iv >= 3 and (next_turn + 1) % auto_iv == 0:
            chapters = new_state.setdefault("chapters", [])
            covered = sum(int(c.get("count") or auto_iv) for c in chapters)
            all_turns_so_far = bundle["turns"] + [{"turn_no": next_turn, "player_input": player_input, "narrative": narrative}]
            slice_turns = all_turns_so_far[covered : covered + auto_iv]
            if len(slice_turns) >= 3:
                ch = await summarize_chapter(
                    chapter_no=len(chapters) + 1,
                    turns_slice=slice_turns,
                    world_name=bundle["world_name"],
                    provider=provider,
                )
                ch["count"] = len(slice_turns)
                chapters.append(ch)
                deltas.append(f"📚 自动归档：{ch['title']}")

        # Layer 0: Living World Autonomous Pulse (paused in 'free' relaxed mode so nothing interrupts cozy/steady flow!)
        world_iv = int((intent.get("mechanics") or {}).get("world_sim_interval", 3) or 0)
        if pacing_speed != "free" and next_turn > 0 and world_iv > 0 and next_turn % world_iv == 0:
            pulse = await tick_living_world(
                intent=intent,
                state=new_state,
                npcs=new_npcs,
                turn_no=next_turn,
                provider=provider,
            )
            locked_names = {n["name"] for n in new_npcs if n.get("lock_level") == "full"}
            w_deltas = apply_world_pulse(new_state, pulse, next_turn, locked_npc_names=locked_names, intent=intent)
            deltas.extend(w_deltas)
            event["world_pulse"] = pulse

        # Atomic DB commit: turn + session state + NPCs
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO turns (session_id, turn_no, mode, player_input, event_json, narrative, options_json, deltas_json, state_snapshot_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id, next_turn, mode, player_input,
                    dumps(event), narrative, dumps(options), dumps(deltas),
                    dumps({"state": state, "clocks": clocks, "npcs": npcs}), now,
                ),
            )
            conn.execute(
                """
                UPDATE sessions
                SET turn_no = ?, narrative_style = ?, state_json = ?, clocks_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (next_turn, chosen_style, dumps(new_state), dumps(new_clocks), now, session_id),
            )
            conn.execute("DELETE FROM npcs WHERE session_id = ?", (session_id,))
            for n in new_npcs:
                conn.execute(
                    """
                    INSERT INTO npcs (id, session_id, name, role, speaking_style, micro_status, attitude, lock_level, knows_json, memoir, updated_turn)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        n["id"], session_id, n["name"], n.get("role", ""),
                        n.get("speaking_style", ""), n.get("micro_status", ""),
                        int(n.get("attitude", 0)), n.get("lock_level", "none"),
                        dumps(n.get("knows") or []), n.get("memoir", ""), int(n.get("updated_turn", next_turn)),
                    ),
                )

        yield _sse("done", {
            "turn_no": next_turn,
            "mode": mode,
            "player_input": player_input,
            "narrative": narrative,
            "options": options,
            "deltas": deltas,
            "check": event.get("check"),
            "emotional_beat": event.get("emotional_beat", ""),
            "event": event,
            "state": new_state,
            "npcs": new_npcs,
            "clocks": new_clocks,
        })
    except Exception as exc:
        yield _sse("error", {"message": f"回合执行失败：{exc}"})
