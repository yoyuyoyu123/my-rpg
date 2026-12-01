import React, { useMemo, useState } from 'react';
import type { ClockEntry, GameState, TurnRecord } from '../types/game';

interface Props {
  intent: Record<string, unknown>;
  state: GameState;
  clocks: ClockEntry[];
  turns: TurnRecord[];
  enableChecks: boolean;
  pacingSpeed: 'free' | 'normal' | 'fast';
  temperature: number;
  onDebugMutate: (payload: { action: string; key?: string; value?: number; text?: string }) => void;
}

const SOURCE_LABEL: Record<string, string> = {
  writer: '写手原生',
  adjudicator_fallback: '裁定兜底',
  default_fallback: '默认保底',
};

export const MonitorPanel: React.FC<Props> = ({
  intent,
  state,
  clocks,
  turns,
  enableChecks,
  pacingSpeed,
  temperature,
  onDebugMutate,
}) => {
  const [inspectView, setInspectView] = useState<'summary' | 'l2' | 'l3' | 'json'>('summary');
  const [newTag, setNewTag] = useState('');

  const nsMap = (intent.narrative_structure as Record<string, string>) || {};
  const recent = useMemo(() => turns.slice(-12).reverse(), [turns]);
  const avgMs = useMemo(() => {
    const msList = recent.map((t) => t.event?.metrics?.total_ms).filter((v): v is number => typeof v === 'number' && v > 0);
    if (!msList.length) return 0;
    return Math.round(msList.reduce((a, b) => a + b, 0) / msList.length);
  }, [recent]);

  const latest = recent[0];
  const lm = latest?.event?.metrics;
  const ldbg = latest?.event?.debug;

  return (
    <>
      <div className="hud-box">
        <h4>▸ ◉ 2.0 三层流水线遥测</h4>
        <div className="stat-grid" style={{ marginBottom: 8 }}>
          <div className="stat-cell">
            <span>最近耗时</span>
            <strong>{lm?.total_ms ? `${(lm.total_ms / 1000).toFixed(1)}s` : '—'}</strong>
          </div>
          <div className="stat-cell">
            <span>均耗(近12)</span>
            <strong>{avgMs ? `${(avgMs / 1000).toFixed(1)}s` : '—'}</strong>
          </div>
          <div className="stat-cell">
            <span>L2 裁定</span>
            <strong>{lm?.adjudicate_ms ? `${lm.adjudicate_ms}ms` : '—'}</strong>
          </div>
          <div className="stat-cell">
            <span>L3 写手</span>
            <strong>{lm?.write_ms ? `${lm.write_ms}ms` : '—'}</strong>
          </div>
          <div className="stat-cell">
            <span>Prompt</span>
            <strong>{lm?.prompt_chars ? `${lm.prompt_chars}字` : '—'}</strong>
          </div>
          <div className="stat-cell">
            <span>选项来源</span>
            <strong>{lm?.options_source ? (SOURCE_LABEL[lm.options_source] || lm.options_source) : '—'}</strong>
          </div>
        </div>
        <div style={{ fontSize: 11, color: 'var(--dm)', lineHeight: 1.5 }}>
          引擎参数：检定 <b>{enableChecks ? '开' : '关'}</b> · 节奏 <b>{pacingSpeed === 'fast' ? '紧凑' : '正常'}</b> · 温度 <b>{temperature.toFixed(2)}</b>
          {ldbg && (
            <>
              <br />
              上下文：Pin <b>{ldbg.pins_count ?? 0}</b> · 世界书 <b>{ldbg.lorebook_total ?? 0}</b> · 历史消息 <b>{ldbg.history_messages ?? 0}</b> · 蓄力连击 <b>{ldbg.buildup_streak ?? 0}</b>
            </>
          )}
        </div>
        {Object.keys(nsMap).length > 0 && (
          <div className="pill-row" style={{ marginTop: 8 }}>
            {Object.entries(nsMap).map(([k, v]) => <span key={k} className="pill">{v}</span>)}
          </div>
        )}
      </div>

      <div className="hud-box">
        <h4>▸ 🛠️ GM 实时调试注入（0额度）</h4>
        {clocks.map((c) => (
          <div key={c.name} className="item-row" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
            <span style={{ fontSize: 11 }}>
              ⏳ {c.name} <b>{c.filled}/{c.size}</b> {c.filled >= c.size ? '🔥' : ''}
            </span>
            <span style={{ display: 'flex', gap: 4 }}>
              <button type="button" className="edit-btn" onClick={() => onDebugMutate({ action: 'clock_tick', key: c.name, value: 1 })}>+1</button>
              <button type="button" className="edit-btn" onClick={() => onDebugMutate({ action: 'clock_reset', key: c.name })}>清零</button>
            </span>
          </div>
        ))}

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 6 }}>
          {Object.keys(state.resources || {}).map((rk) => (
            <span key={rk} style={{ display: 'inline-flex', alignItems: 'center', gap: 2, fontSize: 11, border: '1px solid var(--border)', borderRadius: 6, padding: '2px 5px' }}>
              {rk}
              <button type="button" className="edit-btn" style={{ padding: '0 4px' }} onClick={() => onDebugMutate({ action: 'resource', key: rk, value: 5 })}>+5</button>
              <button type="button" className="edit-btn" style={{ padding: '0 4px' }} onClick={() => onDebugMutate({ action: 'resource', key: rk, value: -5 })}>-5</button>
            </span>
          ))}
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 6 }}>
          <button type="button" className="edit-btn" onClick={() => onDebugMutate({ action: 'xp', value: 50 })}>+50 XP</button>
          <button type="button" className="edit-btn" onClick={() => onDebugMutate({ action: 'stat_points', value: 1 })}>+1 属性点</button>
          {state.encounter?.active && (
            <button type="button" className="edit-btn" style={{ color: 'var(--danger)' }} onClick={() => onDebugMutate({ action: 'encounter_end' })}>强制结束遭遇战</button>
          )}
        </div>

        <div style={{ display: 'flex', gap: 4, marginTop: 6 }}>
          <input
            className="sz-input"
            style={{ flex: 1, padding: '4px 8px', fontSize: 11 }}
            placeholder="注入状态标签（如：轻伤/隐匿）"
            value={newTag}
            onChange={(e) => setNewTag(e.target.value)}
          />
          <button
            type="button"
            className="edit-btn"
            onClick={() => {
              if (newTag.trim()) {
                onDebugMutate({ action: 'status_add', text: newTag.trim() });
                setNewTag('');
              }
            }}
          >
            + 状态
          </button>
        </div>
        {(state.status_tags || []).length > 0 && (
          <div className="pill-row" style={{ marginTop: 6 }}>
            {state.status_tags.map((t) => (
              <button
                key={t}
                type="button"
                className="pill"
                style={{ cursor: 'pointer' }}
                title="点击移除状态"
                onClick={() => onDebugMutate({ action: 'status_del', text: t })}
              >
                ⚡ {t} ✕
              </button>
            ))}
          </div>
        )}
      </div>

      {((state.plot_threads || []).length > 0 || (state.pending_consequences || []).length > 0) && (
        <div className="hud-box">
          <h4>▸ 🌑 GM 幕后透视（明暗双线 & 延时因果雷）</h4>
          {(state.plot_threads || []).map((t) => (
            <div key={t.id} className="item-row" style={{ fontSize: 11 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <strong>[{t.kind}] {t.title}</strong>
                <span style={{ color: 'var(--g)' }}>{t.progress}/{t.max_progress}</span>
              </div>
              {t.secret_note && <div style={{ color: '#c7a4ff', marginTop: 2 }}>幕后真相：{t.secret_note}</div>}
            </div>
          ))}
          {(state.pending_consequences || []).map((c) => (
            <div key={c.id} className="item-row" style={{ fontSize: 11, opacity: c.triggered ? 0.55 : 1 }}>
              <div>
                <strong>{c.triggered ? '✓ 已引爆' : `⏳ 第 ${c.trigger_turn + 1} 幕引爆`}</strong> · 因「{c.cause}」
              </div>
              <div style={{ color: 'var(--danger)', marginTop: 2 }}>→ {c.effect}</div>
            </div>
          ))}
        </div>
      )}

      <div className="hud-box">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
          <h4 style={{ margin: 0 }}>▸ 🔍 回合 Prompt & 事件透视</h4>
          <div style={{ display: 'flex', gap: 3 }}>
            {([
              ['summary', '摘要'],
              ['l2', 'L2裁定'],
              ['l3', 'L3写手'],
              ['json', 'JSON'],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                className={`edit-btn ${inspectView === k ? 'on' : ''}`}
                style={inspectView === k ? { borderColor: 'var(--g)', color: 'var(--g)' } : undefined}
                onClick={() => setInspectView(k)}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {recent.map((t) => {
            const m = t.event?.metrics;
            const d = t.event?.debug;
            const beat = t.event?.emotional_beat;
            const chk = t.event?.check;
            return (
              <details key={t.turn_no} className="item-row" style={{ marginBottom: 0 }}>
                <summary style={{ cursor: 'pointer', color: 'var(--g)', fontSize: 11 }}>
                  T{t.turn_no + 1} {beat ? `· ${beat}` : ''} {m?.total_ms ? `· ${(m.total_ms / 1000).toFixed(1)}s` : ''} {t.options?.length ? `· ${t.options.length}选` : '· 0选'}
                </summary>

                {inspectView === 'summary' && (
                  <div style={{ fontSize: 11, marginTop: 6, lineHeight: 1.5 }}>
                    {m && (
                      <div style={{ color: 'var(--t)' }}>
                        ⏱ L2 {m.adjudicate_ms ?? 0}ms + L3 {m.write_ms ?? 0}ms = {m.total_ms ?? 0}ms · ~{m.est_tokens ?? 0} tok · 选项:{SOURCE_LABEL[m.options_source || ''] || m.options_source || '—'}
                      </div>
                    )}
                    {chk && (
                      <div style={{ color: chk.success ? 'var(--ok)' : 'var(--danger)' }}>
                        🎲 {chk.action} ({chk.attr}{chk.attr_value}×5 + d100:{chk.die} = {chk.total} vs DC{chk.dc} → {chk.outcome})
                      </div>
                    )}
                    {t.event?.event_summary && <div style={{ color: 'var(--dm)' }}>裁定：{t.event.event_summary}</div>}
                    {t.deltas && t.deltas.length > 0 && <div style={{ color: 'var(--g)' }}>变更：{t.deltas.join('；')}</div>}
                  </div>
                )}

                {inspectView === 'l2' && (
                  <div style={{ fontSize: 10, color: 'var(--dm)', marginTop: 6, whiteSpace: 'pre-wrap', maxHeight: 260, overflowY: 'auto' }}>
                    <strong>[Layer 2 裁定 Prompt]</strong>{'\n'}
                    {d?.adjudicator_prompt || '（旧回合未记录 Prompt，新回合将自动捕获）'}
                    {'\n\n'}<strong>[Layer 2 原始返回]</strong>{'\n'}
                    {d?.adjudicator_raw || '—'}
                  </div>
                )}

                {inspectView === 'l3' && (
                  <div style={{ fontSize: 10, color: 'var(--dm)', marginTop: 6, whiteSpace: 'pre-wrap', maxHeight: 260, overflowY: 'auto' }}>
                    <strong>[Layer 3 写手 System Prompt]</strong>{'\n'}
                    {d?.writer_system_prompt || '（旧回合未记录 Prompt，新回合将自动捕获）'}
                    {'\n\n'}<strong>[Layer 3 末尾用户消息]</strong>{'\n'}
                    {d?.writer_last_user || '—'}
                  </div>
                )}

                {inspectView === 'json' && (
                  <div style={{ color: 'var(--dm)', fontSize: 10, marginTop: 6, whiteSpace: 'pre-wrap', maxHeight: 260, overflowY: 'auto' }}>
                    {JSON.stringify(t.event || {}, null, 2)}
                  </div>
                )}
              </details>
            );
          })}
        </div>
      </div>
    </>
  );
};
