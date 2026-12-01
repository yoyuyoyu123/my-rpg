import React, { useMemo, useState } from 'react';
import type { GameState, ManualRollResult, RulesetsPayload } from '../types/game';

interface Props {
  intent: Record<string, unknown>;
  state: GameState;
  rulesets: RulesetsPayload | null;
  busy: boolean;
  onSwitchRuleset: (rulesetId: string) => void;
  onManualRoll: (payload: {
    kind: 'check' | 'dice' | 'san' | 'death_save' | 'compel' | 'flashback' | 'spend_luck' | 'spend_inspiration' | 'push_roll';
    formula?: string;
    action?: string;
    attr?: string;
    skill?: string;
    use_talent?: boolean;
    dc?: number;
    advantage?: 'normal' | 'advantage' | 'disadvantage';
    devils_bargain?: boolean;
  }) => Promise<ManualRollResult>;
  onRest: (kind: 'short' | 'long') => Promise<string[]>;
  onAddItem: (name: string, category: string, desc: string) => void;
  onAddSkill: (name: string, category: string, desc: string) => void;
  onQuickAction: (text: string, mode?: 'action' | 'intent') => void;
}

const repTier = (rep: number) => {
  if (rep >= 60) return { label: '信赖', color: '#5cc88b' };
  if (rep >= 20) return { label: '友善', color: '#8ad8a8' };
  if (rep > -20) return { label: '中立', color: 'var(--dm)' };
  if (rep > -60) return { label: '冷淡', color: '#e2b866' };
  return { label: '敌对', color: '#e27878' };
};

export const TabletopPanel: React.FC<Props> = ({
  intent,
  state,
  rulesets,
  busy,
  onSwitchRuleset,
  onManualRoll,
  onRest,
  onAddItem,
  onAddSkill,
  onQuickAction,
}) => {
  const [subTab, setSubTab] = useState<'play' | 'compendium'>('play');
  const [compSec, setCompSec] = useState<'systems' | 'combos' | 'conds'>('systems');

  const attrNames = Object.keys(state.attrs || {});
  const [attr, setAttr] = useState(attrNames[0] || '');
  const [skill, setSkill] = useState('');
  const [useTalent, setUseTalent] = useState(false);
  const [dc, setDc] = useState(60);
  const [advantage, setAdvantage] = useState<'normal' | 'advantage' | 'disadvantage'>('normal');
  const [devilsBargain, setDevilsBargain] = useState(false);
  const [intentText, setIntentText] = useState('');
  const [rollRes, setRollRes] = useState<ManualRollResult | null>(null);
  const [rollErr, setRollErr] = useState('');
  const [restNotice, setRestNotice] = useState('');
  const [zone, setZone] = useState<'贴身' | '中距' | '远程' | '高地'>('中距');
  const [mainAct, setMainAct] = useState('正面猛攻');
  const [bonusAct, setBonusAct] = useState('无');

  const activeRulesetId = String(intent.ruleset_id || 'wuji_hybrid');
  const activeRs = useMemo(
    () => rulesets?.rulesets.find((r) => r.id === activeRulesetId) || rulesets?.rulesets[0],
    [rulesets, activeRulesetId],
  );
  const isCoc = activeRulesetId === 'coc7e';
  const isD20 = activeRulesetId === 'dnd5e' || activeRulesetId === 'pf2e';
  const enc = state.encounter;
  const factions = state.factions || [];

  const runRoll = async (payload: Parameters<Props['onManualRoll']>[0]) => {
    setRollErr('');
    try {
      const res = await onManualRoll(payload);
      setRollRes(res);
    } catch (e) {
      setRollErr(String(e instanceof Error ? e.message : e));
    }
  };

  const submitRollToStory = () => {
    if (!rollRes) return;
    const desc = intentText.trim() || rollRes.action;
    if (rollRes.kind === 'compel') {
      onQuickAction(
        `【FATE 主动强迫 (Compel) · 已获 +1 命运点】我主动接受眼前的一个戏剧性麻烦或角色弱点发作（${desc}），请立刻让一个棘手但精彩的意外在当前场景爆发！`,
        'intent',
      );
    } else if (rollRes.kind === 'flashback') {
      onQuickAction(
        `【暗夜刀锋 · ⏪ 闪回布局（已承受 +2 压力）】其实在进入这里之前，我早就提前做了一手准备：${desc}。请顺畅切入简短闪回并立刻兑现这份准备！`,
        'intent',
      );
    } else if (rollRes.kind === 'san') {
      onQuickAction(
        `直面异象进行 SAN 理智检定【掷出 ${rollRes.die} vs 理智 ${rollRes.san_before} → ${rollRes.outcome}，理智损失 ${rollRes.loss}（剩余 ${rollRes.san_after}）${rollRes.bout_of_madness ? '，触发疯狂发作！' : ''}，请严格按此结果演绎】`,
      );
    } else if (rollRes.kind === 'check') {
      onQuickAction(
        `我尝试「${desc}」【规则内核 ${activeRs?.short || '无界'} 权威检定(${rollRes.formula})：骰面 ${rollRes.die}，总计 ${rollRes.total} vs 目标/DC ${rollRes.dc} → ${rollRes.outcome}${rollRes.pushed ? '（孤注一掷）' : ''}${rollRes.luck_spent ? `（烧幸运-${rollRes.luck_spent}）` : ''}，请严格按此结果演绎】`,
      );
    } else {
      onQuickAction(
        `我尝试「${desc}」【玩家手动掷出 ${rollRes.formula} = ${rollRes.total}（${rollRes.outcome}），请按此点数演绎结果】`,
      );
    }
    setIntentText('');
  };

  const handleRest = async (kind: 'short' | 'long') => {
    const rec = await onRest(kind);
    setRestNotice(rec.length ? `${kind === 'long' ? '长休' : '短休'}完成：${rec.join('，')}` : '当前状态已满，无需恢复');
  };

  const ds = state.death_saves;

  return (
    <>
      <div style={{ display: 'flex', gap: 6, marginBottom: 8 }}>
        <button
          type="button"
          className={`btn ${subTab === 'play' ? 'primary' : ''}`}
          style={{ flex: 1 }}
          onClick={() => setSubTab('play')}
        >
          🎲 跑团实战
        </button>
        <button
          type="button"
          className={`btn ${subTab === 'compendium' ? 'primary' : ''}`}
          style={{ flex: 1 }}
          onClick={() => setSubTab('compendium')}
        >
          ⚙️ 机制逻辑
        </button>
      </div>

      {subTab === 'play' && (
        <>
          {ds?.active && (
            <div className="hud-box" style={{ borderColor: 'var(--danger)', background: 'rgba(226,120,120,0.16)' }}>
              <h4 style={{ color: 'var(--danger)', marginBottom: 6 }}>☠️ 濒死状态 · 死亡豁免</h4>
              <div style={{ fontSize: 12, marginBottom: 6 }}>
                成功：{'●'.repeat(ds.successes)}{'○'.repeat(Math.max(0, 3 - ds.successes))}　
                失败：{'●'.repeat(ds.failures)}{'○'.repeat(Math.max(0, 3 - ds.failures))}
              </div>
              <button
                type="button"
                className="btn primary"
                style={{ width: '100%' }}
                onClick={() => void runRoll({ kind: 'death_save' })}
              >
                🎲 掷死亡豁免 (1d20 · ≥10成功 / 20回光返照)
              </button>
            </div>
          )}
          <div className="hud-box">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
              <h4 style={{ margin: 0 }}>▸ ⚙️ 规则内核</h4>
              <span className="pill" style={{ fontSize: 10 }}>{activeRs?.badge || 'CRPG'}</span>
            </div>
            <select
              className="btn"
              style={{ width: '100%' }}
              value={activeRulesetId}
              onChange={(e) => onSwitchRuleset(e.target.value)}
            >
              {(rulesets?.rulesets || []).map((r) => (
                <option key={r.id} value={r.id}>{r.name} · {r.badge}</option>
              ))}
            </select>
            {activeRs && (
              <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 6, lineHeight: 1.45 }}>
                {activeRs.action_economy}
              </div>
            )}
          </div>

          {enc?.active && (
            <div className="hud-box" style={{ borderColor: 'rgba(226,120,120,0.6)', background: 'rgba(226,120,120,0.08)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                <h4 style={{ margin: 0, color: 'var(--danger)' }}>⚔️ 遭遇战：{enc.name}</h4>
                <span className="pill" style={{ borderColor: 'var(--danger)', color: 'var(--danger)' }}>第 {enc.round || 1} 轮</span>
              </div>
              {(enc.action_slots || []).length > 0 && (
                <div className="pill-row" style={{ marginBottom: 6 }}>
                  {enc.action_slots!.map((s, idx) => (
                    <span key={idx} className="pill" style={{ borderColor: 'var(--g)', color: 'var(--g)', fontSize: 10 }}>{s}</span>
                  ))}
                </div>
              )}
              {(enc.environment || []).length > 0 && (
                <div className="pill-row" style={{ marginBottom: 8 }}>
                  {enc.environment.map((e) => <span key={e} className="pill">🌫️ {e}</span>)}
                </div>
              )}
              {(enc.enemies || []).map((en, i) => (
                <div key={`${en.name}-${i}`} className="item-row">
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                    <strong>{en.name}</strong>
                    <span style={{ color: 'var(--danger)' }}>HP {en.hp}/{en.max_hp} · {en.stance}</span>
                  </div>
                  <div style={{ height: 5, background: 'rgba(255,255,255,0.1)', borderRadius: 4, margin: '4px 0' }}>
                    <div style={{ width: `${Math.min(100, (en.hp / Math.max(1, en.max_hp)) * 100)}%`, height: '100%', background: 'var(--danger)', borderRadius: 4 }} />
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--g)' }}>下回合意图：{en.intent}</div>
                </div>
              ))}
              <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ display: 'flex', gap: 4 }}>
                  {(['贴身', '中距', '远程', '高地'] as const).map((z) => (
                    <button
                      key={z}
                      type="button"
                      className="edit-btn"
                      style={{ flex: 1, borderColor: zone === z ? 'var(--g)' : undefined, color: zone === z ? 'var(--g)' : undefined }}
                      onClick={() => setZone(z)}
                    >
                      {z === '高地' ? '⛰️高地' : z}
                    </button>
                  ))}
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                  <select className="btn" value={mainAct} onChange={(e) => setMainAct(e.target.value)}>
                    <option value="正面猛攻">⚔️ 主：正面猛攻</option>
                    <option value="精准攻弱点">🎯 主：攻弱点</option>
                    <option value="引爆元素地表联动">🔥 主：元素联动</option>
                    <option value="话术威慑瓦解斗志">🎭 主：威慑破防</option>
                    <option value="举盾防御反击">🛡️ 主：防御反击</option>
                    <option value="掩护战术撤退">💨 主：战术撤退</option>
                  </select>
                  <select className="btn" value={bonusAct} onChange={(e) => setBonusAct(e.target.value)}>
                    <option value="无">附赠：无</option>
                    <option value="顺势抢占高地掩体">🏃 附：抢占高地</option>
                    <option value="顺手紧急包扎急救">💊 附：紧急急救</option>
                    <option value="呼叫队友夹击援护">🤝 附：队友援护</option>
                    <option value="亮出随身底牌压场">✨ 附：亮底牌</option>
                  </select>
                </div>
                <button
                  type="button"
                  className="btn primary"
                  disabled={busy}
                  onClick={() =>
                    onQuickAction(
                      `[力量] 我在「${zone}」站位发动连招：主动作「${mainAct}」${bonusAct !== '无' ? `，并衔接附赠动作「${bonusAct}」` : ''}！`,
                    )
                  }
                >
                  ⚡ 发动单回合电影级连招
                </button>
              </div>
            </div>
          )}

          <div className="hud-box">
            <h4>▸ 🎲 权威跑团骰盘 & 多系统检定</h4>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 8 }}>
              {(['1d20', '1d100', '2d6', '1d10', '1d6'] as const).map((f) => (
                <button key={f} type="button" className="edit-btn" onClick={() => void runRoll({ kind: 'dice', formula: f, action: intentText.trim() || `掷骰 ${f}` })}>
                  🎲 {f}
                </button>
              ))}
              <button
                type="button"
                className="edit-btn"
                style={{ borderColor: '#b388ff', color: '#c7a4ff' }}
                onClick={() => void runRoll({ kind: 'san', action: intentText.trim() || 'SAN 理智检定' })}
              >
                🧠 SAN 检定
              </button>
              <button
                type="button"
                className="edit-btn"
                style={{ borderColor: '#64b5f6', color: '#90caf9' }}
                onClick={() => void runRoll({ kind: 'flashback', action: intentText.trim() || '事前留下的后手或暗藏装备' })}
              >
                ⏪ 闪回 (+2压力)
              </button>
              <button
                type="button"
                className="edit-btn"
                style={{ borderColor: '#ffb74d', color: '#ffcc80' }}
                onClick={() => void runRoll({ kind: 'compel', action: intentText.trim() || '角色弱点或旧敌找上门' })}
              >
                🎭 强迫 (+1命运点)
              </button>
            </div>

            <div className="mini-form" style={{ marginBottom: 8 }}>
              <input
                className="sz-input"
                placeholder="检定意图（如：强行撬锁 / 察言观色 / 闪避伏击）"
                value={intentText}
                onChange={(e) => setIntentText(e.target.value)}
              />
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                <select className="btn" value={attr || attrNames[0] || ''} onChange={(e) => setAttr(e.target.value)}>
                  {attrNames.map((a) => (
                    <option key={a} value={a}>{a} ({state.attrs[a]})</option>
                  ))}
                </select>
                {!isCoc ? (
                  <select className="btn" value={dc} onChange={(e) => setDc(Number(e.target.value))}>
                    <option value={isD20 ? 10 : 45}>轻松 DC {isD20 ? 10 : 45}</option>
                    <option value={isD20 ? 15 : 60}>普通 DC {isD20 ? 15 : 60}</option>
                    <option value={isD20 ? 20 : 75}>困难 DC {isD20 ? 20 : 75}</option>
                    <option value={isD20 ? 24 : 88}>极难 DC {isD20 ? 24 : 88}</option>
                  </select>
                ) : (
                  <div className="btn" style={{ textAlign: 'center', opacity: 0.85, fontSize: 11 }}>
                    CoC 向下检定
                  </div>
                )}
              </div>

              <div style={{ display: 'flex', gap: 4 }}>
                {([
                  ['advantage', isCoc ? '▲ 奖励骰' : '▲ 优势'],
                  ['normal', '● 正常'],
                  ['disadvantage', isCoc ? '▼ 惩罚骰' : '▼ 劣势'],
                ] as const).map(([k, lbl]) => (
                  <button
                    key={k}
                    type="button"
                    className={`edit-btn ${advantage === k ? 'on' : ''}`}
                    style={{ flex: 1, borderColor: advantage === k ? 'var(--g)' : undefined, color: advantage === k ? 'var(--g)' : undefined }}
                    onClick={() => setAdvantage(k)}
                  >
                    {lbl}
                  </button>
                ))}
              </div>

              {(state.skills || []).length > 0 && (
                <select className="btn" value={skill} onChange={(e) => setSkill(e.target.value)}>
                  <option value="">不附加技能</option>
                  {state.skills.map((sk) => (
                    <option key={sk.name} value={sk.name}>✦ {sk.name} ({sk.realm})</option>
                  ))}
                </select>
              )}
              {(state.talents || []).length > 0 && (
                <label style={{ fontSize: 11, color: 'var(--dm)', display: 'flex', alignItems: 'center', gap: 6 }}>
                  <input type="checkbox" checked={useTalent} onChange={(e) => setUseTalent(e.target.checked)} />
                  <span>触发天赋加值：{state.talents[0].slice(0, 18)}</span>
                </label>
              )}
              <label style={{ fontSize: 11, color: '#e2a866', display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                <input type="checkbox" checked={devilsBargain} onChange={(e) => setDevilsBargain(e.target.checked)} />
                <span>😈 恶魔交易（进度钟 +1 换取本掷必得优势/奖励骰）</span>
              </label>
              <button
                type="button"
                className="btn primary"
                onClick={() =>
                  void runRoll({
                    kind: 'check',
                    attr: attr || attrNames[0] || '体魄',
                    skill,
                    use_talent: useTalent,
                    dc,
                    advantage,
                    devils_bargain: devilsBargain,
                    action: intentText.trim() || `${attr || attrNames[0] || '属性'}检定`,
                  })
                }
              >
                🎲 掷 {activeRs?.short || 'CRPG'} 权威检定（0额度）
              </button>
            </div>

            {rollErr && <div style={{ fontSize: 11, color: 'var(--danger)', marginBottom: 6 }}>{rollErr}</div>}

            {rollRes && (
              <div className="item-row" style={{ borderColor: rollRes.success === false || rollRes.bout_of_madness ? 'var(--danger)' : 'var(--g)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                  <strong>{rollRes.action}</strong>
                  <strong style={{ color: rollRes.success === false || rollRes.bout_of_madness ? 'var(--danger)' : 'var(--ok)' }}>
                    {rollRes.outcome}
                  </strong>
                </div>
                <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 3 }}>
                  {rollRes.kind === 'san'
                    ? `1d100=${rollRes.die} vs SAN ${rollRes.san_before} → 损失 ${rollRes.loss}（剩余 ${rollRes.san_after}）`
                    : rollRes.kind === 'check'
                      ? `${rollRes.formula} [${(rollRes.rolls || [rollRes.die]).join(', ')}] → 总 ${rollRes.total} vs 目标/DC ${rollRes.dc}${rollRes.hard ? ` (困难≤${rollRes.hard}/极难≤${rollRes.extreme})` : ''}`
                      : `${rollRes.formula} → [${(rollRes.rolls || []).join(', ')}] = ${rollRes.total}`}
                </div>
                {rollRes.hunger_rolls && rollRes.hunger_rolls.length > 0 && (
                  <div style={{ fontSize: 11, color: 'var(--danger)', marginTop: 3 }}>
                    🩸 失控/心魔骰：[{rollRes.hunger_rolls.join(', ')}]
                  </div>
                )}
                {rollRes.symptom && (
                  <div style={{ fontSize: 11, color: 'var(--danger)', marginTop: 3 }}>🌀 {rollRes.symptom}</div>
                )}
                {rollRes.bargain_cost && (
                  <div style={{ fontSize: 11, color: '#e2a866', marginTop: 3 }}>😈 {rollRes.bargain_cost}</div>
                )}
                {rollRes.skill_ticked && (
                  <div style={{ fontSize: 11, color: 'var(--ok)', marginTop: 3 }}>✓ 技能「{rollRes.skill_ticked}」已打勾（长休结算成长）</div>
                )}
                <div className="item-actions">
                  <button type="button" disabled={busy} onClick={submitRollToStory}>
                    📨 带此结果提交行动
                  </button>
                  {rollRes.kind === 'check' && rollRes.success === false && (rollRes.luck_needed || 0) > 0 && (
                    <button type="button" onClick={() => void runRoll({ kind: 'spend_luck' })}>
                      🍀 烧幸运(-{rollRes.luck_needed})改命
                    </button>
                  )}
                  {rollRes.kind === 'check' && rollRes.success === false && (
                    <button type="button" onClick={() => void runRoll({ kind: 'spend_inspiration', advantage })}>
                      ✨ 激励重掷
                    </button>
                  )}
                  {rollRes.kind === 'check' && rollRes.success === false && !rollRes.pushed && (
                    <button type="button" onClick={() => void runRoll({ kind: 'push_roll', advantage })}>
                      🔥 孤注一掷
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>

          <div className="hud-box">
            <h4>▸ ⛺ 扎营休整</h4>
            <div style={{ display: 'flex', gap: 6 }}>
              <button type="button" className="btn" style={{ flex: 1 }} onClick={() => void handleRest('short')}>
                ☕ 短休 (+40%)
              </button>
              <button type="button" className="btn" style={{ flex: 1 }} onClick={() => void handleRest('long')}>
                ⛺ 长休 (回满)
              </button>
            </div>
            {restNotice && <div style={{ fontSize: 11, color: 'var(--ok)', marginTop: 6 }}>{restNotice}</div>}
            <button
              type="button"
              className="btn"
              style={{ width: '100%', marginTop: 6 }}
              disabled={busy}
              onClick={() => onQuickAction('我在安全角落生火扎营休整，检查随身装备并留意夜色中的动静')}
            >
              🔥 触发营地休整剧情
            </button>
          </div>

          <div className="hud-box">
            <h4>▸ 🤝 阵营声望 ({factions.length})</h4>
            {factions.length === 0 ? (
              <div style={{ fontSize: 12, color: 'var(--dm)' }}>— 尚未与主要势力建立声望 —</div>
            ) : (
              factions.map((f) => {
                const tier = repTier(f.rep);
                return (
                  <div key={f.name} className="item-row">
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                      <strong>{f.name}</strong>
                      <span style={{ color: tier.color }}>{tier.label} ({f.rep > 0 ? `+${f.rep}` : f.rep})</span>
                    </div>
                    {f.note && <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 2 }}>{f.note}</div>}
                  </div>
                );
              })
            )}
          </div>
        </>
      )}

      {subTab === 'compendium' && (
        <div className="hud-box">
          <h4>▸ ⚙️ 引擎内置 CRPG / 跑团机制逻辑</h4>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 8 }}>
            {([
              ['systems', '9大规则内核'],
              ['combos', '地表自动联动'],
              ['conds', '状态自动加减益'],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                className="edit-btn"
                style={compSec === k ? { borderColor: 'var(--g)', color: 'var(--g)' } : undefined}
                onClick={() => setCompSec(k)}
              >
                {lbl}
              </button>
            ))}
          </div>

          {compSec === 'systems' && (rulesets?.rulesets || []).map((r) => (
            <div key={r.id} className="item-row" style={r.id === activeRulesetId ? { borderColor: 'var(--g)' } : undefined}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <strong>{r.name}</strong>
                {r.id === activeRulesetId ? (
                  <span style={{ fontSize: 10, color: 'var(--ok)' }}>✓ 当前生效</span>
                ) : (
                  <button type="button" className="edit-btn" onClick={() => onSwitchRuleset(r.id)}>切换使用</button>
                )}
              </div>
              <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 3 }}>{r.summary}</div>
              <ul style={{ margin: '5px 0 0 14px', padding: 0, fontSize: 11, color: 'var(--t)' }}>
                {r.check_rules.map((cr, idx) => <li key={idx} style={{ marginBottom: 2 }}>{cr}</li>)}
              </ul>
            </div>
          ))}

          {compSec === 'combos' && (
            <>
              <div style={{ fontSize: 11, color: 'var(--g)', marginBottom: 6 }}>
                ⚡ 遭遇战中若现场存在对应环境标签，你的行动触发下列组合时，引擎将自动结算伤害与状态：
              </div>
              {(rulesets?.elemental_combos || []).map((ec) => (
                <div key={ec.id} className="item-row">
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <strong>🔥 {ec.pair}</strong>
                    <span style={{ color: 'var(--g)', fontSize: 11 }}>→ {ec.result}</span>
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 2 }}>{ec.effect}</div>
                </div>
              ))}
            </>
          )}

          {compSec === 'conds' && (
            <>
              <div style={{ fontSize: 11, color: 'var(--g)', marginBottom: 6 }}>
                ⚡ 以下状态标签由引擎真实结算：正面状态自动赋予优势/奖励骰，负面状态自动附加劣势/惩罚骰，燃烧/流血/剧毒每回合自动扣血：
              </div>
              {(rulesets?.conditions_zh || []).map((c) => (
                <div key={c.id} className="item-row">
                  <strong>⚡ {c.name}</strong>
                  <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 2 }}>{c.effect}</div>
                </div>
              ))}
            </>
          )}
        </div>
      )}
    </>
  );
};
