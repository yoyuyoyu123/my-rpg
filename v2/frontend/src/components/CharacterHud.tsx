import React from 'react';
import type { ClockEntry, GameState, NpcEntry } from '../types/game';

interface Props {
  worldName: string;
  turnNo: number;
  state: GameState;
  clocks: ClockEntry[];
  npcs: NpcEntry[];
  openOnMobile?: boolean;
  onCloseMobile?: () => void;
  onOpenSkills?: () => void;
  onOpenTabletop?: () => void;
  onSpendStatPoint?: (attr: string) => void;
  onCompanionAssist?: (compName: string, assistSkill: string) => void;
}

export const CharacterHud: React.FC<Props> = ({
  worldName,
  turnNo,
  state,
  clocks,
  npcs,
  openOnMobile,
  onCloseMobile,
  onOpenSkills,
  onOpenTabletop,
  onSpendStatPoint,
  onCompanionAssist,
}) => {
  const level = state.level || 1;
  const xp = state.xp || 0;
  const xpNeed = level * 100;
  const statPts = state.stat_points || 0;

  return (
    <aside className={`hud-col ${openOnMobile ? 'mobile-open' : ''}`}>
      {openOnMobile && (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <strong style={{ color: 'var(--g)', fontSize: 13 }}>◈ 权威角色状态</strong>
          <button type="button" className="edit-btn" onClick={onCloseMobile}>✕ 收起</button>
        </div>
      )}
      {state.encounter?.active && (
        <div
          className="hud-box"
          style={{ borderColor: 'var(--danger)', background: 'rgba(226,120,120,0.12)', cursor: 'pointer' }}
          onClick={onOpenTabletop}
        >
          <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--danger)' }}>
            ⚔️ 遭遇战：{state.encounter.name} · 第 {state.encounter.round || 1} 轮
          </div>
          <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 2 }}>
            点击切至「🎲 跑团」查看敌方意图与战术动作
          </div>
        </div>
      )}
      <div className="hud-box">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h4 style={{ margin: 0 }}>▸ {worldName}</h4>
          <span className="pill" style={{ padding: '1px 7px', fontSize: 11 }}>Lv.{level}</span>
        </div>
        <div style={{ fontSize: 15, fontWeight: 700, color: 'var(--g)', marginTop: 4 }}>
          {state.name}
          {state.world_epithet && (
            <span style={{ fontSize: 11, fontWeight: 400, color: 'var(--t)', marginLeft: 6 }}>「{state.world_epithet}」</span>
          )}
        </div>
        <div style={{ fontSize: 12, color: 'var(--dm)', marginTop: 2 }}>{state.identity}</div>
        <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 6, display: 'flex', justifyContent: 'space-between' }}>
          <span>XP {xp}/{xpNeed}</span>
          {statPts > 0 && <strong style={{ color: 'var(--ok)' }}>✨ +{statPts} 属性点可分配</strong>}
        </div>
        <div style={{ height: 4, background: 'rgba(255,255,255,0.1)', borderRadius: 4, marginTop: 3 }}>
          <div style={{ width: `${Math.min(100, (xp / Math.max(1, xpNeed)) * 100)}%`, height: '100%', background: 'var(--ok)', borderRadius: 4 }} />
        </div>
        <div style={{ fontSize: 12, marginTop: 6, display: 'flex', justifyContent: 'space-between' }}>
          <span>📍 {state.location || '未知'}</span>
          <span style={{ color: 'var(--dm)' }}>第 {turnNo + 1} 回合</span>
        </div>
        <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 4, display: 'flex', justifyContent: 'space-between' }}>
          <span>🕒 第 {state.world_time?.day || 1} 天 · {state.world_time?.period || '黄昏'} · {state.world_time?.weather || '阴云'}</span>
          {state.profile?.alignment && <span style={{ color: 'var(--g)' }}>{state.profile.alignment}</span>}
        </div>
        {state.story_fsm && (
          <div style={{ marginTop: 6, padding: '5px 8px', borderRadius: 6, background: 'rgba(212,180,118,0.08)', border: '1px solid var(--border)', fontSize: 11, display: 'flex', flexDirection: 'column', gap: 3 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ color: 'var(--g)', fontWeight: 600 }}>⚙ {state.story_fsm.rank_label}</span>
              <span style={{ color: 'var(--dm)' }}>{state.story_fsm.phase_label}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--dm)', fontSize: 10 }}>
              <span>
                {state.story_fsm.allow_new_npc
                  ? (state.story_fsm.beat_mode === 'sequel' ? '☕ 日常/消化续场' : '🎬 行动推进场')
                  : '🔒 独行探索保护期'}
              </span>
              <span>
                {(state.story_fsm.release_threshold ?? 1) <= 1.0
                  ? `⚡ 蓄力势能 ${Math.round((state.story_fsm.potential ?? 0) * 100)}%`
                  : `🎭 ${state.story_fsm.profile_label || '写实硬核模式'}`}
              </span>
            </div>
          </div>
        )}
        {(state.companions || []).length > 0 ? (
          <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 5 }}>
            {(state.companions || []).map((c) => (
              <div key={c.name} style={{ border: '1px solid rgba(92,200,139,0.45)', borderRadius: 6, padding: '5px 7px', fontSize: 11 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <strong style={{ color: 'var(--ok)' }}>🛡️ {c.name}</strong>
                  <span style={{ color: 'var(--dm)' }}>HP {c.hp}/{c.max_hp} · {c.specialty}</span>
                </div>
                <div style={{ color: 'var(--dm)', fontSize: 10, marginTop: 2 }}>{c.assist_skill}</div>
                {onCompanionAssist && (
                  <button
                    type="button"
                    className="edit-btn"
                    style={{ marginTop: 4, fontSize: 10, color: 'var(--ok)', borderColor: 'var(--ok)' }}
                    onClick={() => onCompanionAssist(c.name, c.assist_skill)}
                  >
                    🤝 呼叫援护（优势配合）
                  </button>
                )}
              </div>
            ))}
          </div>
        ) : (state.party || []).length > 0 ? (
          <div className="pill-row" style={{ marginTop: 6 }}>
            {(state.party || []).map((p) => (
              <span key={p} className="pill" style={{ borderColor: 'var(--ok)', color: 'var(--ok)' }}>🛡️ 队友:{p}</span>
            ))}
          </div>
        ) : null}
      </div>

      <div className="hud-box">
        <h4>▸ 属性与资源</h4>
        <div className="stat-grid">
          {Object.entries(state.attrs || {}).map(([k, v]) => (
            <div key={k} className="stat-cell">
              <span>{k}</span>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                <strong>{v}</strong>
                {statPts > 0 && onSpendStatPoint && (
                  <button
                    type="button"
                    className="edit-btn"
                    style={{ padding: '0 4px', fontSize: 10, color: 'var(--ok)', borderColor: 'var(--ok)' }}
                    onClick={() => onSpendStatPoint(k)}
                    title={`消耗 1 属性点提升 ${k}`}
                  >
                    +1
                  </button>
                )}
              </span>
            </div>
          ))}
          {Object.entries(state.resources || {}).map(([k, v]) => (
            <div key={k} className="stat-cell">
              <span>{k}</span>
              <strong>{v}{state.resource_caps?.[k] ? `/${state.resource_caps[k]}` : ''}</strong>
            </div>
          ))}
        </div>
        {(state.inventory || []).some((it) => it.equipped) && (
          <div style={{ fontSize: 11, color: 'var(--g)', marginTop: 6 }}>
            ⚔️ 已穿戴：{(state.inventory || []).filter((it) => it.equipped).map((it) => it.name).join('、')}（检定/护甲已自动生效）
          </div>
        )}
        {(state.status_tags || []).length > 0 && (
          <div className="pill-row" style={{ marginTop: 8 }}>
            {state.status_tags.map((t) => <span key={t} className="pill">⚡ {t}</span>)}
          </div>
        )}
      </div>

      <div className="hud-box">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
          <h4 style={{ margin: 0 }}>▸ 天赋与技能</h4>
          {onOpenSkills && <button type="button" className="edit-btn" onClick={onOpenSkills}>施展/修炼</button>}
        </div>
        {(state.talents || []).map((t) => (
          <div key={t} style={{ fontSize: 12, color: 'var(--g)', marginBottom: 6 }}>★ {t}</div>
        ))}
        {(state.skills || []).map((sk) => (
          <div
            key={sk.name}
            style={{ fontSize: 12, marginBottom: 4, cursor: 'pointer' }}
            onClick={onOpenSkills}
            title="点击打开技能面板施展或修炼"
          >
            {sk.active ? '☯ ' : '✦ '}<strong>{sk.name}</strong>{' '}
            <span style={{ color: 'var(--dm)' }}>({sk.realm} · {sk.proficiency}%)</span>
            {sk.active && <span style={{ color: 'var(--g)', fontSize: 10, marginLeft: 4 }}>[专注]</span>}
            {sk.improve_tick && <span style={{ color: 'var(--ok)', fontSize: 10, marginLeft: 4 }}>✓待成长</span>}
          </div>
        ))}
      </div>

      {clocks.length > 0 && (
        <div className="hud-box">
          <h4>▸ 局势进度钟</h4>
          {clocks.map((c) => (
            <div key={c.name} style={{ fontSize: 12, marginBottom: 6 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>⏳ {c.name}</span><span>{c.filled}/{c.size}</span>
              </div>
              <div style={{ height: 5, background: 'rgba(255,255,255,0.1)', borderRadius: 4, marginTop: 4 }}>
                <div style={{ width: `${Math.min(100, (c.filled / Math.max(1, c.size)) * 100)}%`, height: '100%', background: 'var(--g)', borderRadius: 4 }} />
              </div>
            </div>
          ))}
        </div>
      )}

      {npcs.length > 0 && (
        <div className="hud-box">
          <h4>▸ 在场人物微状态</h4>
          {npcs.slice(0, 5).map((n) => (
            <div key={n.id} className="npc-chip">
              <div><strong>{n.name}</strong> <span style={{ color: 'var(--dm)', fontSize: 11 }}>{n.role}</span></div>
              <div className="npc-micro">· {n.micro_status || '注视局势'}</div>
            </div>
          ))}
        </div>
      )}
    </aside>
  );
};
