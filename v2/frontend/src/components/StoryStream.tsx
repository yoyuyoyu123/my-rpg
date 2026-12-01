import React, { useEffect, useRef, useState } from 'react';
import type { CheckResult, TurnRecord } from '../types/game';

interface Props {
  turns: TurnRecord[];
  worldPremise?: string;
  clearGoal?: string;
  mainQuestStep?: string;
  streamingText: string;
  stageLabel: string;
  liveCheck: CheckResult | null;
  busy: boolean;
  onPickOption: (opt: string) => void;
  onEditTurn: (turnNo: number, newText: string) => Promise<void>;
}

function renderParagraphs(text: string) {
  return text
    .split(/\n+/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line, i) => {
      const parts = line.split(/(\*\*[^*]+\*\*)/g).map((seg, j) =>
        seg.startsWith('**') && seg.endsWith('**') ? <strong key={j}>{seg.slice(2, -2)}</strong> : seg,
      );
      return <p key={i}>{parts}</p>;
    });
}

export const StoryStream: React.FC<Props> = ({
  turns,
  worldPremise,
  clearGoal,
  mainQuestStep,
  streamingText,
  stageLabel,
  liveCheck,
  busy,
  onPickOption,
  onEditTurn,
}) => {
  const endRef = useRef<HTMLDivElement | null>(null);
  const [editingTurn, setEditingTurn] = useState<number | null>(null);
  const [draft, setDraft] = useState('');

  useEffect(() => {
    if (turns.length > 1 || streamingText) {
      endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [turns.length, streamingText, stageLabel]);

  const startEdit = (t: TurnRecord) => {
    setEditingTurn(t.turn_no);
    setDraft(t.narrative);
  };

  const saveEdit = async (turnNo: number) => {
    await onEditTurn(turnNo, draft);
    setEditingTurn(null);
  };

  return (
    <div className="story-scroll">
      {(worldPremise || clearGoal || mainQuestStep) && (
        <details open className="nar-card" style={{ marginBottom: 14, padding: '10px 14px', borderColor: 'rgba(226,184,102,0.45)', background: 'rgba(226,184,102,0.06)' }}>
          <summary style={{ cursor: 'pointer', fontSize: 12, fontWeight: 700, color: 'var(--g)' }}>
            📌 本局明牌 · 世界现状与当前目标（随时可收起）
          </summary>
          <div style={{ fontSize: 13, marginTop: 6, lineHeight: 1.65 }}>
            {worldPremise && <div><strong>🌍 世界现状：</strong>{worldPremise}</div>}
            {clearGoal && <div style={{ color: 'var(--g)', marginTop: 3 }}><strong>🎯 核心目标：</strong>{clearGoal}</div>}
            {mainQuestStep && <div style={{ color: 'var(--dm)', fontSize: 12, marginTop: 3 }}><strong>▸ 眼前推进：</strong>{mainQuestStep}</div>}
          </div>
        </details>
      )}
      {turns.map((t, idx) => {
        const isLast = idx === turns.length - 1;
        const chk = t.event?.check;
        return (
          <div key={t.turn_no} className="turn-block">
            {t.turn_no > 0 && t.player_input && (
              <div className={`ply-bubble ${t.mode === 'intent' ? 'intent' : ''}`}>
                {t.mode === 'intent' ? '🔮 意念 · ' : ''}{t.player_input}
              </div>
            )}
            {t.event?.passive_check && (
              <div className="check-badge" style={{ borderColor: 'rgba(179,136,255,0.55)', color: '#d7beff' }}>
                {t.event.passive_check.label} · 直觉洞察已触发
              </div>
            )}
            {t.event?.surface_combo && (
              <div className="check-badge" style={{ borderColor: 'rgba(226,184,102,0.7)' }}>
                ⚡ 环境地表联动：{t.event.surface_combo.combo}
              </div>
            )}
            {chk && (
              <div className={`check-badge ${chk.success ? '' : 'fail'}`}>
                {chk.opposed ? (
                  <>
                    ⚔️ {chk.action}对抗｜你 <strong>{chk.total}</strong> vs {chk.opposed.npc_name} <strong>{chk.opposed.npc_total}</strong>
                    {chk.equip_bonus ? ` (含装备+${chk.equip_bonus})` : ''} → <strong>{chk.outcome}</strong>
                  </>
                ) : (
                  <>
                    🎲 {chk.action}｜骰 {chk.die} · 总 {chk.total} / 目标 {chk.dc}
                    {chk.equip_bonus ? ` (含装备+${chk.equip_bonus})` : ''} → <strong>{chk.outcome}</strong>
                  </>
                )}
              </div>
            )}
            <div className="nar-card">
              {editingTurn === t.turn_no ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <textarea
                    className="action-input"
                    style={{ minHeight: 160 }}
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                  />
                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                    <button className="btn" onClick={() => setEditingTurn(null)}>取消</button>
                    <button className="btn primary" onClick={() => saveEdit(t.turn_no)}>保存修订（免额度）</button>
                  </div>
                </div>
              ) : (
                <>
                  {renderParagraphs(t.narrative)}
                  <div className="nar-foot">
                    <button type="button" className="edit-btn" onClick={() => startEdit(t)}>
                      📝 修订这段
                    </button>
                  </div>
                </>
              )}
            </div>
            {t.deltas && t.deltas.length > 0 && (() => {
              const bgPrefixes = ['🌍', '🦋', '📅', '🕸️', '👤 幕后', '📚', '🌟', '💹', '⛈️', '🎭 '];
              const core = t.deltas.filter((d) => !bgPrefixes.some((p) => d.startsWith(p)) && !d.includes('局势变为'));
              const bg = t.deltas.filter((d) => !core.includes(d));
              return (
                <>
                  {core.length > 0 && (
                    <div className="delta-pill">— 本回合 · {core.slice(0, 4).join(' · ')}{core.length > 4 ? ` 等${core.length}项` : ''} —</div>
                  )}
                  {bg.length > 0 && (
                    <details style={{ textAlign: 'center', margin: '2px 0 6px' }}>
                      <summary style={{ cursor: 'pointer', fontSize: 11, color: 'var(--dm)', listStyle: 'none' }}>
                        🌍 后台世界同步演化了 {bg.length} 项动态（点击展开）
                      </summary>
                      <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 4, lineHeight: 1.6, textAlign: 'left', padding: '6px 10px', background: 'rgba(255,255,255,0.03)', borderRadius: 6 }}>
                        {bg.map((b, bi) => <div key={bi}>· {b}</div>)}
                      </div>
                    </details>
                  )}
                </>
              );
            })()}
            {isLast && !busy && t.options && t.options.length > 0 && (
              <div className="opts-list">
                {t.options.map((opt, i) => (
                  <button key={i} type="button" className="opt-btn" onClick={() => onPickOption(opt)}>
                    <strong style={{ color: 'var(--g)', marginRight: 8 }}>{i + 1}</strong>
                    {opt}
                  </button>
                ))}
              </div>
            )}
          </div>
        );
      })}

      {busy && (
        <div className="turn-block">
          {liveCheck && (
            <div className={`check-badge ${liveCheck.success ? '' : 'fail'}`}>
              🎲 {liveCheck.action} → <strong>{liveCheck.outcome}</strong> ({liveCheck.total}/{liveCheck.dc})
            </div>
          )}
          {stageLabel && <div className="delta-pill">▸ {stageLabel}</div>}
          {streamingText && <div className="nar-card">{renderParagraphs(streamingText)}</div>}
        </div>
      )}
      <div ref={endRef} />
    </div>
  );
};
