import React, { useState } from 'react';
import type { ProviderOption } from '../api/client';
import type { ClockEntry, GameState, InventoryItem, ManualRollResult, NpcEntry, RulesetsPayload, SkillEntry, TurnRecord, WorldLexicon } from '../types/game';
import { MapPanel } from './MapPanel';
import { MonitorPanel } from './MonitorPanel';
import { ChapterSummaryBox, ClueBoardBox, EndingBox, LivingWorldBox, PerkPickerBox, ShopAndCraftBox } from './Phase2Panels';
import { StyleLibraryBox } from './StyleLibraryBox';
import { TabletopPanel } from './TabletopPanel';

export type DrawerTab = 'map' | 'tabletop' | 'inventory' | 'skills' | 'npcs' | 'memory' | 'events' | 'menu';

interface Props {
  sessionId: string;
  tab: DrawerTab;
  openOnMobile: boolean;
  intent: Record<string, unknown>;
  onIntentUpdated: (intent: Record<string, unknown>) => void;
  state: GameState;
  rulesets: RulesetsPayload | null;
  lexicon: WorldLexicon | null;
  inventory: InventoryItem[];
  skills: SkillEntry[];
  npcs: NpcEntry[];
  clocks: ClockEntry[];
  turns: TurnRecord[];
  providers: ProviderOption[];
  provider: string;
  temperature: number;
  fontSize: number;
  lineHeight: number;
  enableChecks: boolean;
  pacingSpeed: 'free' | 'normal' | 'fast';
  busy: boolean;
  onChangeTab: (t: DrawerTab) => void;
  onCloseMobile: () => void;
  onQuickAction: (text: string, mode?: 'action' | 'intent') => void;
  onAddItem: (name: string, category: string, desc: string) => void;
  onToggleEquip: (item: InventoryItem) => void;
  onAddSkill: (name: string, category: string, desc: string) => void;
  onToggleSkillActive: (name: string) => void;
  onUpdateNpcLock: (npcId: string, lock: 'none' | 'profile' | 'full') => void;
  onMemoryAction: (payload: { kind: 'pin_add' | 'pin_del' | 'lore_add' | 'lore_del'; id?: string; name?: string; keywords?: string[]; text?: string }) => void;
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
  onDebugMutate: (payload: { action: string; key?: string; value?: number; text?: string }) => void;
  onUpdateProfile: (payload: {
    alignment?: string;
    high_concept?: string;
    flaw?: string;
    ideal?: string;
    bond?: string;
    backstory?: string;
    weather?: string;
    period?: string;
    toggle_party_npc?: string;
  }) => void;
  onChangeProvider: (p: string) => void;
  onChangeTemperature: (t: number) => void;
  onChangeFontSize: (fs: number) => void;
  onChangeLineHeight: (lh: number) => void;
  onChangeEnableChecks: (v: boolean) => void;
  onChangePacingSpeed: (v: 'free' | 'normal' | 'fast') => void;
  onRollback: () => void;
  onForkSave: () => void;
  onExportNovel: () => void;
  onExportJson: () => void;
  onGeneratePerks: (count: number) => Promise<void>;
  onPickPerk: (index: number) => Promise<void>;
  onOpenShop: (count: number) => Promise<void>;
  onBuyShopItem: (itemId: string, bargain: boolean) => Promise<string>;
  onCraftItems: (itemIds: string[], goal: string) => Promise<{ name: string; trait?: string }>;
  onSummarizeChapter: (interval: number) => Promise<void>;
  onAddClue: (title: string, detail: string) => Promise<void>;
  onDeduceClues: (clueIds: string[], hypothesis: string) => Promise<{ title: string; conclusion: string }>;
  onClaimLoot: () => void;
  onTravelNode: (nodeName: string) => void;
  onEvaluateEnding: () => Promise<void>;
  onTickWorld: () => Promise<void>;
  onAddCalendar: (title: string, triggerDay: number, location: string) => Promise<void>;
  onUpdateHaven: (payload: { name?: string; add_facility?: string; upgrade?: boolean }) => Promise<void>;
  onAddRelation: (a: string, b: string, kind: string) => Promise<void>;
  onUpdateMechanics: (payload: { solo_mode?: boolean; clue_board?: boolean; travel_encounters?: boolean; post_combat_loot?: boolean; auto_chapter_interval?: number; world_sim_interval?: number }) => void;
  onExportModule: () => void;
  onBackLobby: () => void;
}

export const SideDrawer: React.FC<Props> = ({
  sessionId,
  tab,
  openOnMobile,
  intent,
  onIntentUpdated,
  state,
  rulesets,
  lexicon,
  inventory,
  skills,
  npcs,
  clocks,
  turns,
  providers,
  provider,
  temperature,
  fontSize,
  lineHeight,
  enableChecks,
  pacingSpeed,
  busy,
  onChangeTab,
  onCloseMobile,
  onQuickAction,
  onAddItem,
  onToggleEquip,
  onAddSkill,
  onToggleSkillActive,
  onUpdateNpcLock,
  onMemoryAction,
  onSwitchRuleset,
  onManualRoll,
  onRest,
  onDebugMutate,
  onUpdateProfile,
  onChangeProvider,
  onChangeTemperature,
  onChangeFontSize,
  onChangeLineHeight,
  onChangeEnableChecks,
  onChangePacingSpeed,
  onRollback,
  onForkSave,
  onExportNovel,
  onExportJson,
  onGeneratePerks,
  onPickPerk,
  onOpenShop,
  onBuyShopItem,
  onCraftItems,
  onSummarizeChapter,
  onAddClue,
  onDeduceClues,
  onClaimLoot,
  onTravelNode,
  onEvaluateEnding,
  onTickWorld,
  onAddCalendar,
  onUpdateHaven,
  onAddRelation,
  onUpdateMechanics,
  onExportModule,
  onBackLobby,
}) => {
  const [newName, setNewName] = useState('');
  const [newDesc, setNewDesc] = useState('');
  const [newKws, setNewKws] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [pFlaw, setPFlaw] = useState(state.profile?.flaw || '');
  const [pIdeal, setPIdeal] = useState(state.profile?.ideal || '');
  const [pBond, setPBond] = useState(state.profile?.bond || '');
  const [pSaved, setPSaved] = useState(false);

  const pins = (intent.pins as Array<{ id: string; text: string }>) || [];
  const lorebook = (intent.lorebook as Array<{ id: string; name: string; keywords: string[]; text: string }>) || [];

  const submitAdd = (kind: 'item' | 'skill') => {
    if (!newName.trim()) return;
    if (kind === 'item') onAddItem(newName.trim(), '物品', newDesc.trim());
    else onAddSkill(newName.trim(), '专长', newDesc.trim());
    setNewName('');
    setNewDesc('');
    setShowAdd(false);
  };

  return (
    <aside className={`drawer-col ${openOnMobile ? 'mobile-open' : ''}`}>
      <div className="drawer-tabs">
        {([
          ['map', '🗺️ 地图'],
          ['tabletop', state.encounter?.active ? '⚔️ 跑团' : '🎲 跑团'],
          ['inventory', '▣ 背包'],
          ['skills', '✦ 技能'],
          ['npcs', '♟ 人物'],
          ['memory', '🔒 记忆'],
          ['events', '◉ 监视'],
          ['menu', '⚙ 设置'],
        ] as const).map(([k, label]) => (
          <button
            key={k}
            type="button"
            className={`dtab ${tab === k ? 'on' : ''}`}
            onClick={() => { onChangeTab(k); setShowAdd(false); }}
          >
            {label}
          </button>
        ))}
        <button type="button" className="dtab close-mob" onClick={onCloseMobile}>✕</button>
      </div>

      {tab === 'map' && (
        <>
          <MapPanel
            location={state.location}
            mapNodes={state.map_nodes || []}
            quests={state.quests || []}
            lootPending={state.loot_pending}
            busy={busy}
            onTravel={(nodeName) => {
              onCloseMobile();
              onTravelNode(nodeName);
            }}
            onExploreCurrent={(loc) => {
              onCloseMobile();
              onQuickAction(`我在「${loc}」仔细搜查周边环境、隐蔽通道与可收集物资，并留意附近可前往的区域`);
            }}
            onAdvanceQuest={(q) => {
              onCloseMobile();
              onQuickAction(`我围绕任务「${q.title}」立刻行动：${q.next_step || '推进下一步目标'}`);
            }}
            onClaimLoot={onClaimLoot}
          />
          <LivingWorldBox
            state={state}
            lexicon={lexicon}
            busy={busy}
            onTickWorld={onTickWorld}
            onAddCalendar={onAddCalendar}
            onUpdateHaven={onUpdateHaven}
            onAddRelation={onAddRelation}
          />
          {((intent.mechanics as { clue_board?: boolean } | undefined)?.clue_board !== false) && (
            <ClueBoardBox
              state={state}
              busy={busy}
              onAddClue={onAddClue}
              onDeduceClues={onDeduceClues}
              onQuickAction={(txt) => { onCloseMobile(); onQuickAction(txt); }}
            />
          )}
        </>
      )}

      {tab === 'tabletop' && (
        <TabletopPanel
          intent={intent}
          state={state}
          rulesets={rulesets}
          busy={busy}
          onSwitchRuleset={onSwitchRuleset}
          onManualRoll={onManualRoll}
          onRest={onRest}
          onAddItem={onAddItem}
          onAddSkill={onAddSkill}
          onQuickAction={(text, m) => {
            onCloseMobile();
            onQuickAction(text, m);
          }}
        />
      )}

      {tab === 'inventory' && (
        <>
          <div className="hud-box">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <h4 style={{ margin: 0 }}>▸ 权威背包 ({inventory.length})</h4>
              <button type="button" className="edit-btn" onClick={() => setShowAdd((v) => !v)}>+ 添置</button>
            </div>
            {showAdd && (
              <div className="mini-form">
                <input className="sz-input" placeholder="物品名称" value={newName} onChange={(e) => setNewName(e.target.value)} />
                <input className="sz-input" placeholder="简短描述（可选）" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} />
                <button type="button" className="btn primary" onClick={() => submitAdd('item')}>放入背包（0额度）</button>
              </div>
            )}
            {inventory.length === 0 ? (
              <div style={{ fontSize: 12, color: 'var(--dm)' }}>— 背包为空 —</div>
            ) : (
              inventory.map((it) => (
                <div key={it.id} className="item-row">
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <strong>{it.equipped ? '⚔️ ' : ''}{it.name}</strong>
                    <span style={{ color: 'var(--g)' }}>×{it.quantity}</span>
                  </div>
                  {(it.trait || it.check_bonus || it.armor) && (
                    <div style={{ fontSize: 10, color: 'var(--ok)', marginTop: 2 }}>
                      {it.trait || ''} {it.check_bonus ? `检定+${it.check_bonus}` : ''} {it.armor ? `护甲+${it.armor}` : ''}
                    </div>
                  )}
                  {it.description && <div style={{ color: 'var(--dm)', marginTop: 2 }}>{it.description}</div>}
                  <div className="item-actions">
                    <button disabled={busy} onClick={() => { onCloseMobile(); onQuickAction(`我仔细端详随身带着的「${it.name}」`); }}>🔍 端详</button>
                    <button disabled={busy} onClick={() => { onCloseMobile(); onQuickAction(`我拿出并使用「${it.name}」`); }}>✦ 使用</button>
                    <button disabled={busy} onClick={() => onToggleEquip(it)}>{it.equipped ? '卸下' : '穿戴'}</button>
                    <button disabled={busy} onClick={() => { onCloseMobile(); onQuickAction(`我将「${it.name}」展示或赠予眼前之人`); }}>🎁 示人</button>
                  </div>
                </div>
              ))
            )}
          </div>
          <ShopAndCraftBox
            state={state}
            busy={busy}
            onOpenShop={onOpenShop}
            onBuyShopItem={onBuyShopItem}
            onCraftItems={onCraftItems}
            onQuickAction={(txt) => { onCloseMobile(); onQuickAction(txt); }}
          />
        </>
      )}

      {tab === 'skills' && (
        <>
          <PerkPickerBox
            state={state}
            busy={busy}
            onGeneratePerks={onGeneratePerks}
            onPickPerk={onPickPerk}
          />
          <div className="hud-box">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
            <h4 style={{ margin: 0 }}>▸ 技能与专长 ({skills.length})</h4>
            <button type="button" className="edit-btn" onClick={() => setShowAdd((v) => !v)}>+ 自创</button>
          </div>
          {showAdd && (
            <div className="mini-form">
              <input className="sz-input" placeholder="技能/武学名称" value={newName} onChange={(e) => setNewName(e.target.value)} />
              <input className="sz-input" placeholder="招式或效果描述" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} />
              <button type="button" className="btn primary" onClick={() => submitAdd('skill')}>录入技能（0额度）</button>
            </div>
          )}
          {skills.length === 0 ? (
            <div style={{ fontSize: 12, color: 'var(--dm)' }}>— 尚未掌握技能 —</div>
          ) : (
            skills.map((sk) => (
              <div key={sk.name} className="item-row">
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <strong>{sk.active ? '☯ ' : ''}{sk.name}</strong>
                  <span style={{ color: 'var(--g)' }}>{sk.realm} · {sk.proficiency}%</span>
                </div>
                {sk.description && <div style={{ color: 'var(--dm)', marginTop: 2 }}>{sk.description}</div>}
                <div className="item-actions">
                  <button disabled={busy} onClick={() => { onCloseMobile(); onQuickAction(`我当场施展「${sk.name}」应对眼前局面`); }}>⚡ 施展</button>
                  <button disabled={busy} onClick={() => { onCloseMobile(); onQuickAction(`我趁眼前间隙专心修炼演练「${sk.name}」，体会其中诀窍`); }}>🥋 修炼</button>
                  <button disabled={busy} onClick={() => onToggleSkillActive(sk.name)}>{sk.active ? '停转' : '☯ 运转'}</button>
                </div>
              </div>
            ))
          )}
          </div>
        </>
      )}

      {tab === 'npcs' && (
        <>
          <div className="hud-box">
            <h4>▸ 🎭 主角人格档案（阵营 / 缺陷 / 羁绊）</h4>
            <div className="mini-form">
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                <select
                  className="btn"
                  value={state.profile?.alignment || '中立善良'}
                  onChange={(e) => onUpdateProfile({ alignment: e.target.value })}
                >
                  {['守序善良', '中立善良', '混乱善良', '守序中立', '绝对中立', '混乱中立', '守序邪恶', '中立邪恶', '混乱邪恶'].map((al) => (
                    <option key={al} value={al}>⚖️ {al}</option>
                  ))}
                </select>
                <select
                  className="btn"
                  value={state.world_time?.weather || '阴云'}
                  onChange={(e) => onUpdateProfile({ weather: e.target.value })}
                >
                  {['晴朗', '阴云', '酸雨', '沙暴', '浓雾', '雷暴', '寒雪'].map((w) => (
                    <option key={w} value={w}>🌤️ {w}</option>
                  ))}
                </select>
              </div>
              <input className="sz-input" placeholder="致命缺陷/麻烦（如：轻信旧友、旧伤发作）" value={pFlaw} onChange={(e) => setPFlaw(e.target.value)} />
              <input className="sz-input" placeholder="核心信念（如：绝不抛下同行者）" value={pIdeal} onChange={(e) => setPIdeal(e.target.value)} />
              <input className="sz-input" placeholder="重要羁绊（如：寻找失踪的妹妹）" value={pBond} onChange={(e) => setPBond(e.target.value)} />
              <button
                type="button"
                className="btn primary"
                onClick={() => {
                  onUpdateProfile({ flaw: pFlaw, ideal: pIdeal, bond: pBond });
                  setPSaved(true);
                  setTimeout(() => setPSaved(false), 1800);
                }}
              >
                {pSaved ? '✓ 已注入 AI 叙事内核' : '保存角色档案（0额度）'}
              </button>
            </div>
          </div>

          <div className="hud-box">
            <h4>▸ ♟ 人物誌 & 小队招募（命格半锁／全锁）</h4>
            {npcs.length === 0 ? (
              <div style={{ fontSize: 12, color: 'var(--dm)' }}>— 暂无人物 —</div>
            ) : (
              npcs.map((n) => {
                const inParty = (state.party || []).includes(n.name);
                return (
                  <div key={n.id} className="item-row" style={inParty ? { borderColor: 'var(--ok)' } : undefined}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong>{inParty ? '🛡️ ' : ''}{n.name}</strong>
                      <select
                        style={{ fontSize: 11, background: 'var(--bg)', color: 'var(--t)', border: '1px solid var(--border)', borderRadius: 4 }}
                        value={n.lock_level}
                        onChange={(e) => onUpdateNpcLock(n.id, e.target.value as 'none' | 'profile' | 'full')}
                      >
                        <option value="none">随波逐流</option>
                        <option value="profile">🔐 半锁人设</option>
                        <option value="full">🔒 全锁</option>
                      </select>
                    </div>
                    <div style={{ color: 'var(--dm)', marginTop: 2 }}>{n.role} · 态度 {n.attitude}</div>
                    {n.speaking_style && <div style={{ color: 'var(--dm)', fontSize: 11 }}>口癖：{n.speaking_style}</div>}
                    <div style={{ color: 'var(--g)', fontSize: 11, marginTop: 2 }}>此刻：{n.micro_status}</div>
                    <div className="item-actions">
                      <button disabled={busy} onClick={() => { onCloseMobile(); onQuickAction(`我转头看向${n.name}，直接开口向对方试探打听情况`); }}>💬 交谈</button>
                      <button onClick={() => onUpdateProfile({ toggle_party_npc: n.name })}>
                        {inParty ? '✕ 移出小队' : '🛡️ 邀请入队'}
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {(state.chronicle || []).length > 0 && (
            <div className="hud-box">
              <h4>▸ 📜 重大因果编年史 ({state.chronicle!.length})</h4>
              {state.chronicle!.slice().reverse().map((c, idx) => (
                <div key={idx} className="item-row" style={{ fontSize: 11, color: 'var(--t)' }}>
                  · {c}
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {tab === 'memory' && (
        <>
          <ChapterSummaryBox state={state} busy={busy} onSummarizeChapter={onSummarizeChapter} />
          <div className="hud-box">
            <h4>▸ 🔒 锁定硬设定（永久生效）</h4>
            <div className="mini-form">
              <input className="sz-input" placeholder="输入必须永久遵守的规则或设定…" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} />
              <button type="button" className="btn primary" onClick={() => { if (newDesc.trim()) { onMemoryAction({ kind: 'pin_add', text: newDesc.trim() }); setNewDesc(''); } }}>+ 锁定设定</button>
            </div>
            {pins.length === 0 ? <div style={{ fontSize: 12, color: 'var(--dm)' }}>— 暂无锁定设定 —</div> : pins.map((p) => (
              <div key={p.id} className="item-row" style={{ display: 'flex', justifyContent: 'space-between', gap: 6 }}>
                <span>{p.text}</span>
                <button type="button" className="edit-btn" onClick={() => onMemoryAction({ kind: 'pin_del', id: p.id })}>✕</button>
              </div>
            ))}
          </div>

          <div className="hud-box">
            <h4>▸ 📖 关键词世界书（自动触发）</h4>
            <div className="mini-form">
              <input className="sz-input" placeholder="条目名称（如：黑水帮）" value={newName} onChange={(e) => setNewName(e.target.value)} />
              <input className="sz-input" placeholder="触发关键词（逗号分隔）" value={newKws} onChange={(e) => setNewKws(e.target.value)} />
              <input className="sz-input" placeholder="设定内容…" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} />
              <button type="button" className="btn primary" onClick={() => {
                if (newName.trim() && newDesc.trim()) {
                  onMemoryAction({ kind: 'lore_add', name: newName.trim(), keywords: newKws.split(/[,，]/).map((s) => s.trim()).filter(Boolean), text: newDesc.trim() });
                  setNewName(''); setNewKws(''); setNewDesc('');
                }
              }}>+ 添加世界书</button>
            </div>
            {lorebook.length === 0 ? <div style={{ fontSize: 12, color: 'var(--dm)' }}>— 世界书为空 —</div> : lorebook.map((lb) => (
              <div key={lb.id} className="item-row">
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <strong>{lb.name}</strong>
                  <button type="button" className="edit-btn" onClick={() => onMemoryAction({ kind: 'lore_del', id: lb.id })}>✕</button>
                </div>
                <div style={{ color: 'var(--g)', fontSize: 11 }}>词：{(lb.keywords || []).join(' / ')}</div>
                <div style={{ color: 'var(--dm)', marginTop: 2 }}>{lb.text}</div>
              </div>
            ))}
          </div>
        </>
      )}

      {tab === 'events' && (
        <MonitorPanel
          intent={intent}
          state={state}
          clocks={clocks}
          turns={turns}
          enableChecks={enableChecks}
          pacingSpeed={pacingSpeed}
          temperature={temperature}
          onDebugMutate={onDebugMutate}
        />
      )}

      {tab === 'menu' && (
        <>
          <StyleLibraryBox sessionId={sessionId} intent={intent} onIntentUpdated={onIntentUpdated} />
          <div className="hud-box" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <h4>▸ ⚙ 引擎控制与自适应机制</h4>
            <label style={{ fontSize: 12, color: 'var(--dm)' }}>
              模型后端：
              <select className="btn" style={{ width: '100%', marginTop: 4 }} value={provider} onChange={(e) => onChangeProvider(e.target.value)}>
                {providers.filter((p) => p.configured).map((p) => (
                  <option key={p.id} value={p.id}>{p.label} · {p.default_model}</option>
                ))}
              </select>
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)' }}>
              推进节奏：
              <select
                className="btn"
                style={{ width: '100%', marginTop: 4 }}
                value={pacingSpeed}
                onChange={(e) => onChangePacingSpeed(e.target.value as 'free' | 'normal' | 'fast')}
              >
                <option value="free">☁️ 自由慢游（初版 1.0 手感 · 绝不催进度）</option>
                <option value="normal">📖 正常节奏（稳步推进）</option>
                <option value="fast">⚡ 紧凑爽推（防拖沓，2回合必见推进）</option>
              </select>
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)', display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
              <input type="checkbox" checked={enableChecks} onChange={(e) => onChangeEnableChecks(e.target.checked)} />
              <span>启用风险检定（关闭则纯剧情推进）</span>
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)', display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={Boolean((intent.mechanics as { solo_mode?: boolean } | undefined)?.solo_mode)}
                onChange={(e) => onUpdateMechanics({ solo_mode: e.target.checked })}
              />
              <span>🐺 独行侠模式（不强塞队友）</span>
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)', display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={(intent.mechanics as { clue_board?: boolean } | undefined)?.clue_board !== false}
                onChange={(e) => onUpdateMechanics({ clue_board: e.target.checked })}
              />
              <span>🔍 启用线索推理板</span>
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)', display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={(intent.mechanics as { travel_encounters?: boolean } | undefined)?.travel_encounters !== false}
                onChange={(e) => onUpdateMechanics({ travel_encounters: e.target.checked })}
              />
              <span>⚠️ 危险区旅行随机遭遇</span>
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)', display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={(intent.mechanics as { post_combat_loot?: boolean } | undefined)?.post_combat_loot !== false}
                onChange={(e) => onUpdateMechanics({ post_combat_loot: e.target.checked })}
              />
              <span>🎁 战后自动掉落战利品</span>
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)' }}>
              活世界自动演化间隔（回合，0=关闭）：
              <input
                type="number"
                min={0}
                max={30}
                className="sz-input"
                style={{ marginTop: 4 }}
                value={Number((intent.mechanics as { world_sim_interval?: number } | undefined)?.world_sim_interval ?? 3)}
                onChange={(e) => onUpdateMechanics({ world_sim_interval: Math.max(0, Number(e.target.value) || 0) })}
              />
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)' }}>
              自动后台分章间隔（0=关闭）：
              <input
                type="number"
                min={0}
                max={50}
                className="sz-input"
                style={{ marginTop: 4 }}
                value={Number((intent.mechanics as { auto_chapter_interval?: number } | undefined)?.auto_chapter_interval ?? 10)}
                onChange={(e) => onUpdateMechanics({ auto_chapter_interval: Math.max(0, Number(e.target.value) || 0) })}
              />
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)' }}>
              写手温度：{temperature.toFixed(2)}
              <input type="range" min="0.3" max="1.2" step="0.05" value={temperature} onChange={(e) => onChangeTemperature(Number(e.target.value))} style={{ width: '100%' }} />
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)' }}>
              正文字号：{fontSize}px
              <input type="range" min="13" max="20" step="1" value={fontSize} onChange={(e) => onChangeFontSize(Number(e.target.value))} style={{ width: '100%' }} />
            </label>
            <label style={{ fontSize: 12, color: 'var(--dm)' }}>
              正文行高：{lineHeight.toFixed(2)}
              <input type="range" min="1.55" max="2.2" step="0.05" value={lineHeight} onChange={(e) => onChangeLineHeight(Number(e.target.value))} style={{ width: '100%' }} />
            </label>
            <h4 style={{ marginTop: 6 }}>▸ 常用指令 & 导出</h4>
            <button type="button" className="btn" disabled={busy} onClick={() => { onCloseMobile(); onQuickAction('我环顾四周，仔细观察周围环境、出口与在场人物的异样细节'); }}>👁️ 环顾四周</button>
            <button type="button" className="btn" disabled={busy} onClick={() => { onCloseMobile(); onQuickAction('让眼前局势出现一个意想不到的转折或新线索', 'intent'); }}>🔮 导演埋入奇遇</button>
            <button type="button" className="btn" disabled={busy} onClick={() => { onCloseMobile(); onQuickAction('跳过琐碎过程，直接推进到下一个有冲突的关键时刻', 'intent'); }}>⏩ 导演快进到高潮</button>
            <button type="button" className="btn" disabled={busy || turns.length <= 1} onClick={() => { onCloseMobile(); onRollback(); }}>↩ 撤销上一回合</button>
            <button type="button" className="btn" disabled={busy} onClick={() => { onCloseMobile(); onForkSave(); }}>🌿 创建平行分支存档 (S/L)</button>
            <button type="button" className="btn" onClick={onExportNovel}>📖 导出网文精排版 (.md)</button>
            <button type="button" className="btn" onClick={onExportModule}>📦 导出跑团模组包 (.json)</button>
            <button type="button" className="btn" onClick={onExportJson}>⇩ 导出完整存档 JSON</button>
            <button type="button" className="btn" disabled={busy} onClick={() => { onCloseMobile(); onBackLobby(); }}>⇄ 返回开局大厅</button>
          </div>
          <EndingBox state={state} busy={busy} onEvaluateEnding={onEvaluateEnding} />
        </>
      )}
    </aside>
  );
};
