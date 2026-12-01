import React, { useState } from 'react';
import type { GameState, WorldLexicon } from '../types/game';

interface PerkProps {
  state: GameState;
  busy: boolean;
  onGeneratePerks: (count: number) => Promise<void>;
  onPickPerk: (index: number) => Promise<void>;
}

export const PerkPickerBox: React.FC<PerkProps> = ({ state, busy, onGeneratePerks, onPickPerk }) => {
  const [count, setCount] = useState(3);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');
  const pending = state.pending_perks || [];
  const perkPts = state.perk_points ?? (state.talents?.length <= 1 ? 1 : 0);

  const draw = async () => {
    setLoading(true);
    setErr('');
    try {
      await onGeneratePerks(count);
    } catch (e) {
      setErr(String(e instanceof Error ? e.message : e));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="hud-box">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
        <h4 style={{ margin: 0 }}>▸ ✨ 流派专长 (可用 {perkPts} 点)</h4>
        <select
          className="edit-btn"
          value={count}
          onChange={(e) => setCount(Number(e.target.value))}
          title="自由设置每次抽取的候选数量"
        >
          {[2, 3, 4, 5, 6].map((n) => (
            <option key={n} value={n}>{n} 选 1</option>
          ))}
        </select>
      </div>
      <button
        type="button"
        className="btn primary"
        style={{ width: '100%', marginBottom: pending.length ? 8 : 0 }}
        disabled={busy || loading || perkPts <= 0}
        onClick={() => void draw()}
      >
        {loading ? '正在量身构筑专长…' : perkPts > 0 ? `🎲 消耗 1 专长点抽取 (${count} 选 1)` : '🔒 专长点已用完（升级后获得 +1）'}
      </button>
      {err && <div style={{ fontSize: 11, color: 'var(--danger)', marginTop: 4 }}>{err}</div>}
      {pending.map((p, idx) => (
        <div key={`${p.name}-${idx}`} className="item-row" style={{ borderColor: 'var(--g)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <strong>★ {p.name}</strong>
            <span className="pill" style={{ fontSize: 10, padding: '1px 6px' }}>{p.archetype}</span>
          </div>
          <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 3 }}>{p.effect}</div>
          <div className="item-actions">
            <button type="button" disabled={busy} onClick={() => void onPickPerk(idx)}>
              ✓ 选定此底牌
            </button>
          </div>
        </div>
      ))}
    </div>
  );
};

interface ShopCraftProps {
  state: GameState;
  busy: boolean;
  onOpenShop: (count: number) => Promise<void>;
  onBuyShopItem: (itemId: string, bargain: boolean) => Promise<string>;
  onCraftItems: (itemIds: string[], goal: string) => Promise<{ name: string; trait?: string }>;
  onQuickAction: (text: string) => void;
}

export const ShopAndCraftBox: React.FC<ShopCraftProps> = ({
  state,
  busy,
  onOpenShop,
  onBuyShopItem,
  onCraftItems,
  onQuickAction,
}) => {
  const [shopCount, setShopCount] = useState(4);
  const [shopLoading, setShopLoading] = useState(false);
  const [shopMsg, setShopMsg] = useState('');
  const [craftIds, setCraftIds] = useState<string[]>([]);
  const [craftGoal, setCraftGoal] = useState('');
  const [craftLoading, setCraftLoading] = useState(false);
  const [forgedName, setForgedName] = useState('');

  const shop = state.active_shop;
  const inv = state.inventory || [];

  const toggleCraft = (id: string) => {
    setCraftIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleOpenShop = async () => {
    setShopLoading(true);
    setShopMsg('');
    try {
      await onOpenShop(shopCount);
    } finally {
      setShopLoading(false);
    }
  };

  const handleBuy = async (itemId: string, bargain: boolean) => {
    setShopMsg('');
    try {
      const msg = await onBuyShopItem(itemId, bargain);
      setShopMsg(msg);
    } catch (e) {
      setShopMsg(String(e instanceof Error ? e.message : e));
    }
  };

  const handleCraft = async () => {
    if (craftIds.length < 2) return;
    setCraftLoading(true);
    setForgedName('');
    try {
      const res = await onCraftItems(craftIds, craftGoal.trim());
      setForgedName(`${res.name}${res.trait ? ` ${res.trait}` : ''}`);
      setCraftIds([]);
      setCraftGoal('');
    } catch (e) {
      setShopMsg(String(e instanceof Error ? e.message : e));
    } finally {
      setCraftLoading(false);
    }
  };

  return (
    <>
      <div className="hud-box">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
          <h4 style={{ margin: 0 }}>▸ 🏪 奇物黑市 & 议价交易</h4>
          <select className="edit-btn" value={shopCount} onChange={(e) => setShopCount(Number(e.target.value))}>
            {[3, 4, 5, 6, 8].map((n) => (
              <option key={n} value={n}>{n} 件货</option>
            ))}
          </select>
        </div>
        <button
          type="button"
          className="btn"
          style={{ width: '100%', marginBottom: 8 }}
          disabled={busy || shopLoading}
          onClick={() => void handleOpenShop()}
        >
          {shopLoading ? '正在打探当地奇物…' : `🛍️ 打开「${state.location || '当地'}」奇物货架`}
        </button>
        {shopMsg && <div style={{ fontSize: 11, color: 'var(--g)', marginBottom: 6 }}>{shopMsg}</div>}
        {shop && (
          <>
            <div style={{ fontSize: 11, color: 'var(--dm)', marginBottom: 6 }}>
              <strong>{shop.shop_name}</strong> · {shop.keeper}
            </div>
            {(shop.items || []).map((it) => (
              <div key={it.id} className="item-row">
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <strong>{it.name}</strong>
                  <span style={{ color: 'var(--g)' }}>{it.price} {shop.currency_key}</span>
                </div>
                <div style={{ fontSize: 10, color: 'var(--ok)', marginTop: 2 }}>
                  {it.trait || it.category} {it.check_bonus ? `· 检定+${it.check_bonus}` : ''} {it.armor ? `· 护甲+${it.armor}` : ''}
                </div>
                {it.description && <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 2 }}>{it.description}</div>}
                <div className="item-actions">
                  <button type="button" onClick={() => void handleBuy(it.id, false)}>💰 购买</button>
                  <button type="button" onClick={() => void handleBuy(it.id, true)}>🎭 议价买(8折)</button>
                </div>
              </div>
            ))}
          </>
        )}
      </div>

      <div className="hud-box">
        <h4>▸ 🔨 改装合成工坊（任选 2+ 件材料）</h4>
        {inv.length < 2 ? (
          <div style={{ fontSize: 11, color: 'var(--dm)' }}>至少需要 2 件随身物品才能组合改装</div>
        ) : (
          <>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 6 }}>
              {inv.map((it) => {
                const on = craftIds.includes(it.id);
                return (
                  <button
                    key={it.id}
                    type="button"
                    className="edit-btn"
                    style={on ? { borderColor: 'var(--g)', color: 'var(--g)' } : undefined}
                    onClick={() => toggleCraft(it.id)}
                  >
                    {on ? '✓ ' : ''}{it.name}
                  </button>
                );
              })}
            </div>
            <input
              className="sz-input"
              style={{ marginBottom: 6 }}
              placeholder="改装意图（可选，如：做成简易电击器）"
              value={craftGoal}
              onChange={(e) => setCraftGoal(e.target.value)}
            />
            <button
              type="button"
              className="btn primary"
              style={{ width: '100%' }}
              disabled={busy || craftLoading || craftIds.length < 2}
              onClick={() => void handleCraft()}
            >
              {craftLoading ? '正在打造改装件…' : `⚡ 消耗所选 ${craftIds.length} 件材料合成`}
            </button>
            {forgedName && (
              <div className="item-row" style={{ marginTop: 6, borderColor: 'var(--ok)' }}>
                <div style={{ fontSize: 11, color: 'var(--ok)' }}>✨ 改装成功并已穿戴：{forgedName}</div>
                <div className="item-actions">
                  <button type="button" disabled={busy} onClick={() => onQuickAction(`我亮出刚改装好的「${forgedName}」，当场试锋检验威力！`)}>
                    🔥 当场试锋入戏
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </>
  );
};

interface ChapterProps {
  state: GameState;
  busy: boolean;
  onSummarizeChapter: (interval: number) => Promise<void>;
}

export const ChapterSummaryBox: React.FC<ChapterProps> = ({ state, busy, onSummarizeChapter }) => {
  const [interval, setIntervalVal] = useState(10);
  const [loading, setLoading] = useState(false);
  const chapters = state.chapters || [];

  const run = async () => {
    setLoading(true);
    try {
      await onSummarizeChapter(interval);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="hud-box">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
        <h4 style={{ margin: 0 }}>▸ 📚 长程分章摘要 ({chapters.length})</h4>
        <select className="edit-btn" value={interval} onChange={(e) => setIntervalVal(Number(e.target.value))}>
          {[5, 8, 10, 15, 20].map((n) => (
            <option key={n} value={n}>每 {n} 幕/章</option>
          ))}
        </select>
      </div>
      <button
        type="button"
        className="btn"
        style={{ width: '100%', marginBottom: chapters.length ? 8 : 0 }}
        disabled={busy || loading}
        onClick={() => void run()}
      >
        {loading ? '正在凝练卷宗摘要…' : '📖 凝练最新章节摘要（防长局失忆）'}
      </button>
      {chapters.map((ch) => (
        <div key={ch.chapter_no} className="item-row">
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
            <strong>{ch.title}</strong>
            <span style={{ color: 'var(--g)' }}>{ch.turn_range || `第${ch.chapter_no}章`}</span>
          </div>
          <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 3 }}>{ch.summary}</div>
        </div>
      ))}
    </div>
  );
};

interface ClueProps {
  state: GameState;
  busy: boolean;
  onAddClue: (title: string, detail: string) => Promise<void>;
  onDeduceClues: (clueIds: string[], hypothesis: string) => Promise<{ title: string; conclusion: string }>;
  onQuickAction: (text: string) => void;
}

export const ClueBoardBox: React.FC<ClueProps> = ({ state, busy, onAddClue, onDeduceClues, onQuickAction }) => {
  const [picked, setPicked] = useState<string[]>([]);
  const [hypo, setHypo] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [newDetail, setNewDetail] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ title: string; conclusion: string } | null>(null);
  const clues = state.clues || [];

  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  const runDeduce = async () => {
    if (picked.length < 2) return;
    setLoading(true);
    try {
      const res = await onDeduceClues(picked, hypo.trim());
      setResult(res);
      setPicked([]);
      setHypo('');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="hud-box">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
        <h4 style={{ margin: 0 }}>▸ 🔍 线索推理板 ({clues.length})</h4>
        <button type="button" className="edit-btn" onClick={() => setShowAdd((v) => !v)}>+ 记线索</button>
      </div>
      {showAdd && (
        <div className="mini-form" style={{ marginBottom: 8 }}>
          <input className="sz-input" placeholder="线索标题（如：带血的怀表）" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} />
          <input className="sz-input" placeholder="关键细节或疑点" value={newDetail} onChange={(e) => setNewDetail(e.target.value)} />
          <button
            type="button"
            className="btn primary"
            onClick={() => {
              if (newTitle.trim()) {
                void onAddClue(newTitle.trim(), newDetail.trim());
                setNewTitle(''); setNewDetail(''); setShowAdd(false);
              }
            }}
          >
            钉上推理板（0额度）
          </button>
        </div>
      )}
      {clues.length === 0 ? (
        <div style={{ fontSize: 11, color: 'var(--dm)' }}>— 探索、对话或被动洞察将自动收集线索，也可手动钉上 —</div>
      ) : (
        <>
          {clues.map((c) => {
            const on = picked.includes(c.id);
            return (
              <div
                key={c.id}
                className="item-row"
                style={{ cursor: 'pointer', borderColor: on ? 'var(--g)' : undefined }}
                onClick={() => toggle(c.id)}
              >
                <div style={{ fontSize: 12 }}>
                  <strong>{on ? '☑ ' : '☐ '}{c.title}</strong>
                </div>
                {c.detail && <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 2 }}>{c.detail}</div>}
              </div>
            );
          })}
          <input
            className="sz-input"
            style={{ marginTop: 6, marginBottom: 6 }}
            placeholder="你的推理猜想（可选）"
            value={hypo}
            onChange={(e) => setHypo(e.target.value)}
          />
          <button
            type="button"
            className="btn primary"
            style={{ width: '100%' }}
            disabled={busy || loading || picked.length < 2}
            onClick={() => void runDeduce()}
          >
            {loading ? '正在串联证据推演…' : `🧠 串联所选 ${picked.length} 条线索推理破局`}
          </button>
        </>
      )}
      {result && (
        <div className="item-row" style={{ marginTop: 8, borderColor: 'var(--ok)' }}>
          <strong style={{ color: 'var(--ok)' }}>💡 {result.title}</strong>
          <div style={{ fontSize: 11, color: 'var(--t)', marginTop: 3 }}>{result.conclusion}</div>
          <div className="item-actions">
            <button
              type="button"
              disabled={busy}
              onClick={() => onQuickAction(`[智识] 我将串联出的真相「${result.title}」当场摊牌揭露：${result.conclusion}`)}
            >
              🔥 当场摊牌揭露真相
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

interface EndingProps {
  state: GameState;
  busy: boolean;
  onEvaluateEnding: () => Promise<void>;
}

export const EndingBox: React.FC<EndingProps> = ({ state, busy, onEvaluateEnding }) => {
  const [loading, setLoading] = useState(false);
  const ending = state.ending;

  const run = async () => {
    setLoading(true);
    try {
      await onEvaluateEnding();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="hud-box">
      <h4>▸ 🏆 终局结团 & 网文尾声</h4>
      <button
        type="button"
        className="btn primary"
        style={{ width: '100%', marginBottom: ending ? 8 : 0 }}
        disabled={busy || loading}
        onClick={() => void run()}
      >
        {loading ? '正在撰写终章尾声…' : ending ? '🔄 重新评估结团结局' : '🏆 触发结团 · 生成网文终章与成就'}
      </button>
      {ending && (
        <div className="item-row" style={{ borderColor: 'var(--g)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <strong style={{ color: 'var(--g)' }}>{ending.ending_title}</strong>
            <span className="pill" style={{ fontSize: 10 }}>{ending.ending_grade}</span>
          </div>
          <div style={{ fontSize: 12, color: 'var(--t)', marginTop: 6, lineHeight: 1.65, whiteSpace: 'pre-wrap' }}>
            {ending.epilogue}
          </div>
          {(ending.character_fates || []).length > 0 && (
            <div style={{ marginTop: 8 }}>
              <div style={{ fontSize: 11, color: 'var(--g)', marginBottom: 4 }}>人物归宿：</div>
              {ending.character_fates.map((cf, i) => (
                <div key={i} style={{ fontSize: 11, color: 'var(--dm)', marginBottom: 2 }}>
                  · <strong>{cf.name}</strong>：{cf.fate}
                </div>
              ))}
            </div>
          )}
          {(ending.achievements || []).length > 0 && (
            <div className="pill-row" style={{ marginTop: 8 }}>
              {ending.achievements.map((a, i) => (
                <span key={i} className="pill">🏅 {a}</span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

interface WorldPulseProps {
  state: GameState;
  lexicon: WorldLexicon | null;
  busy: boolean;
  onTickWorld: () => Promise<void>;
  onAddCalendar: (title: string, triggerDay: number, location: string) => Promise<void>;
  onUpdateHaven: (payload: { name?: string; add_facility?: string; upgrade?: boolean }) => Promise<void>;
  onAddRelation: (a: string, b: string, kind: string) => Promise<void>;
}

export const LivingWorldBox: React.FC<WorldPulseProps> = ({
  state,
  lexicon,
  busy,
  onTickWorld,
  onAddCalendar,
  onUpdateHaven,
  onAddRelation,
}) => {
  const [loading, setLoading] = useState(false);
  const [calTitle, setCalTitle] = useState('');
  const [calDay, setCalDay] = useState((state.world_time?.day || 1) + 2);
  const [havenName, setHavenName] = useState(state.haven?.name || '');
  const [facName, setFacName] = useState('');
  const [relA, setRelA] = useState('');
  const [relB, setRelB] = useState('');
  const [relKind, setRelKind] = useState('好友');

  const lex: WorldLexicon = lexicon || {
    theme_kind: 'adventure',
    groups_label: '势力与圈子',
    attention_label: '区域热度/关注度',
    fame_label: '名望',
    aura_label: '威慑/气场',
    trust_label: '信用',
    haven_label: '专属据点/家园',
    ambient_label: '宏观氛围',
    calendar_label: '世界日程',
    economy_label: '当地行情',
  };

  const events = state.world_events || [];
  const news = state.world_news || [];
  const threads = state.plot_threads || [];
  const npcLives = state.npc_lives || [];
  const priceMult = state.world_economy?.price_multiplier ?? 1.0;
  const imp = state.impression || { fame: 0, aura: 0, trust: 0 };
  const att = state.attention || { level: 0, reason: '风平浪静' };
  const cal = state.world_calendar || [];
  const rels = state.npc_relations || [];
  const haven = state.haven;
  const ambient = state.world_ambient;

  const run = async () => {
    setLoading(true);
    try {
      await onTickWorld();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="hud-box">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
        <h4 style={{ margin: 0 }}>▸ 🌍 活世界沙盘 & 蝴蝶效应</h4>
        <button type="button" className="edit-btn" disabled={busy || loading} onClick={() => void run()}>
          {loading ? '演化中…' : '⚡ 推进世界'}
        </button>
      </div>

      <div className="stat-grid" style={{ marginBottom: 8 }}>
        <div className="stat-cell"><span>{lex.fame_label}</span><strong>{imp.fame}</strong></div>
        <div className="stat-cell"><span>{lex.aura_label}</span><strong>{imp.aura}</strong></div>
        <div className="stat-cell"><span>{lex.trust_label}</span><strong>{imp.trust}</strong></div>
        <div className="stat-cell"><span>{lex.attention_label}</span><strong>{att.level}</strong></div>
        <div className="stat-cell"><span>{lex.economy_label}</span><strong>×{priceMult.toFixed(2)}</strong></div>
        <div className="stat-cell"><span>{lex.ambient_label}</span><strong>{ambient?.trend || '平稳'}</strong></div>
      </div>

      {ambient?.name && (
        <div style={{ fontSize: 11, color: 'var(--dm)', marginBottom: 6 }}>
          🌤️ {ambient.name}：{ambient.effect || '平稳流转'}
        </div>
      )}

      <details style={{ marginBottom: 6 }}>
        <summary style={{ fontSize: 11, color: 'var(--g)', cursor: 'pointer' }}>
          📅 {lex.calendar_label} ({cal.filter((c) => c.status !== 'done').length} 项待发生)
        </summary>
        {cal.map((c) => (
          <div key={c.id} className="item-row" style={{ marginTop: 4, fontSize: 11 }}>
            <strong>第 {c.trigger_day} 天 · {c.title}</strong>{' '}
            <span style={{ color: c.status === 'active' ? 'var(--ok)' : 'var(--g)' }}>
              [{c.status === 'active' ? '今日到来!' : c.status === 'done' ? '已结束' : '倒计时'}]
            </span>
            {c.desc && <div style={{ color: 'var(--dm)' }}>{c.desc}</div>}
          </div>
        ))}
        <div style={{ display: 'flex', gap: 4, marginTop: 6 }}>
          <input className="sz-input" style={{ flex: 1, padding: '3px 6px', fontSize: 11 }} placeholder="新日程（如：烟火大会/拍卖会）" value={calTitle} onChange={(e) => setCalTitle(e.target.value)} />
          <input type="number" className="sz-input" style={{ width: 54, padding: '3px 6px', fontSize: 11 }} value={calDay} onChange={(e) => setCalDay(Number(e.target.value))} title="第几天触发" />
          <button
            type="button"
            className="edit-btn"
            onClick={() => {
              if (calTitle.trim()) {
                void onAddCalendar(calTitle.trim(), calDay, state.location);
                setCalTitle('');
              }
            }}
          >
            +
          </button>
        </div>
      </details>

      <details style={{ marginBottom: 6 }}>
        <summary style={{ fontSize: 11, color: 'var(--g)', cursor: 'pointer' }}>
          🏡 {lex.haven_label} {haven?.name ? `· ${haven.name} Lv.${haven.level}` : '（点击建立）'}
        </summary>
        <div className="mini-form" style={{ marginTop: 6 }}>
          <div style={{ display: 'flex', gap: 4 }}>
            <input className="sz-input" style={{ flex: 1, padding: '3px 6px', fontSize: 11 }} placeholder={`命名你的${lex.haven_label}`} value={havenName} onChange={(e) => setHavenName(e.target.value)} />
            <button type="button" className="edit-btn" onClick={() => havenName.trim() && void onUpdateHaven({ name: havenName.trim() })}>定名</button>
            {haven?.name && <button type="button" className="edit-btn" onClick={() => void onUpdateHaven({ upgrade: true })}>升级</button>}
          </div>
          <div style={{ display: 'flex', gap: 4 }}>
            <input className="sz-input" style={{ flex: 1, padding: '3px 6px', fontSize: 11 }} placeholder={`添置设施（如：${lex.facility_examples || '工作台/花园/药圃'}）`} value={facName} onChange={(e) => setFacName(e.target.value)} />
            <button
              type="button"
              className="edit-btn"
              onClick={() => {
                if (facName.trim()) {
                  void onUpdateHaven({ add_facility: facName.trim() });
                  setFacName('');
                }
              }}
            >
              + 设施
            </button>
          </div>
          {(haven?.facilities || []).length > 0 && (
            <div className="pill-row">
              {haven!.facilities.map((f) => <span key={f} className="pill">🏠 {f}</span>)}
            </div>
          )}
        </div>
      </details>

      <details style={{ marginBottom: 6 }}>
        <summary style={{ fontSize: 11, color: 'var(--g)', cursor: 'pointer' }}>
          🕸️ NPC 关系网 ({rels.length} 条 · 态度自动传导)
        </summary>
        {rels.map((r, i) => (
          <div key={i} style={{ fontSize: 11, color: 'var(--dm)', marginTop: 3 }}>
            <strong>{r.a}</strong> —<span style={{ color: 'var(--g)' }}>{r.kind}</span>→ <strong>{r.b}</strong>
          </div>
        ))}
        <div style={{ display: 'flex', gap: 4, marginTop: 6 }}>
          <input className="sz-input" style={{ width: '30%', padding: '3px 5px', fontSize: 11 }} placeholder="人物A" value={relA} onChange={(e) => setRelA(e.target.value)} />
          <input className="sz-input" style={{ width: '28%', padding: '3px 5px', fontSize: 11 }} placeholder="关系" value={relKind} onChange={(e) => setRelKind(e.target.value)} />
          <input className="sz-input" style={{ width: '30%', padding: '3px 5px', fontSize: 11 }} placeholder="人物B" value={relB} onChange={(e) => setRelB(e.target.value)} />
          <button
            type="button"
            className="edit-btn"
            onClick={() => {
              if (relA.trim() && relB.trim() && relKind.trim()) {
                void onAddRelation(relA.trim(), relB.trim(), relKind.trim());
                setRelA(''); setRelB('');
              }
            }}
          >
            +
          </button>
        </div>
      </details>
      {threads.length > 0 && (
        <div style={{ marginBottom: 6 }}>
          {threads.map((t) => (
            <div key={t.id} className="item-row" style={{ borderColor: t.kind === '暗线' ? 'rgba(179,136,255,0.45)' : 'rgba(92,200,139,0.4)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
                <strong>{t.kind === '暗线' ? '🌑 暗线 · 暗流涌动' : `☀️ 明线 · ${t.title}`}</strong>
                <span style={{ color: 'var(--g)' }}>{t.progress}/{t.max_progress}</span>
              </div>
              <div style={{ fontSize: 10, color: 'var(--dm)', marginTop: 2 }}>
                {t.kind === '暗线' ? '（幕后暗流正在推进，详情可在 GM 监视器查看）' : t.next_beat}
              </div>
            </div>
          ))}
        </div>
      )}
      {npcLives.length > 0 && (
        <details style={{ marginBottom: 6 }}>
          <summary style={{ fontSize: 11, color: 'var(--g)', cursor: 'pointer' }}>
            👤 NPC 幕后行踪 ({npcLives.length})
          </summary>
          {npcLives.slice(-5).map((nl) => (
            <div key={nl.name} style={{ fontSize: 11, color: 'var(--dm)', marginTop: 4 }}>
              <strong>{nl.name}</strong>（📍{nl.location}）：{nl.offscreen_action}
            </div>
          ))}
        </details>
      )}
      {events.map((ev, i) => (
        <div key={`${ev.title}-${i}`} className="item-row">
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
            <strong>🌋 {ev.title}</strong>
            <span style={{ color: 'var(--g)' }}>{ev.stage} ({ev.progress}/{ev.max_stage})</span>
          </div>
          <div style={{ height: 4, background: 'rgba(255,255,255,0.1)', borderRadius: 4, margin: '4px 0' }}>
            <div style={{ width: `${Math.min(100, (ev.progress / Math.max(1, ev.max_stage)) * 100)}%`, height: '100%', background: '#e2a866', borderRadius: 4 }} />
          </div>
          {ev.impact && <div style={{ fontSize: 10, color: 'var(--dm)' }}>{ev.impact}</div>}
        </div>
      ))}
      {news.length === 0 ? (
        <div style={{ fontSize: 11, color: 'var(--dm)' }}>— 世界将在后台每数回合自动演化，或点右上角立即推演 —</div>
      ) : (
        news.slice(-5).reverse().map((n) => (
          <div key={n.id} className="item-row" style={n.caused_by_player ? { borderColor: 'rgba(226,184,102,0.55)' } : undefined}>
            <div style={{ fontSize: 11 }}>
              <span style={{ color: n.caused_by_player ? 'var(--g)' : 'var(--ok)', marginRight: 4 }}>
                {n.caused_by_player ? '🦋 因你而起' : '📰 世态动态'}
              </span>
              <strong>{n.headline}</strong>
            </div>
            {n.detail && <div style={{ fontSize: 11, color: 'var(--dm)', marginTop: 2 }}>{n.detail}</div>}
          </div>
        ))
      )}
    </div>
  );
};
