import React, { useEffect, useState } from 'react';
import {
  addClue,
  addNpcRelation,
  buyShopItem,
  campRest,
  claimLoot,
  craftItems,
  debugMutate,
  deduceClues,
  editTurnNarrative,
  evaluateEnding,
  exportCampaignModule,
  exportNovelMarkdown,
  fetchAuthStatus,
  fetchHealth,
  fetchRulesets,
  fetchSession,
  fetchSessions,
  fetchWorldLexicon,
  fetchWorlds,
  forkSession,
  generatePerks,
  loginWithPassword,
  logoutAccess,
  manualRoll,
  mutateCalendar,
  mutateInventory,
  mutateMemory,
  mutateSkills,
  openShop,
  pickPerk,
  rollTravel,
  rollbackSession,
  spendStatPoint,
  streamTurn,
  summarizeChapter,
  switchSessionRuleset,
  tickLivingWorld,
  updateHaven,
  updateMechanics,
  updateNpcLock,
  updateProfile,
  type ProviderOption,
} from './api/client';
import { ActionBar } from './components/ActionBar';
import { CharacterHud } from './components/CharacterHud';
import { SessionZero } from './components/SessionZero';
import { SideDrawer, type DrawerTab } from './components/SideDrawer';
import { StoryStream } from './components/StoryStream';
import type { CheckResult, InventoryItem, NarrativeStyle, ReadingTheme, RulesetsPayload, SessionBundle, TurnRecord, WorldLexicon, WorldMeta } from './types/game';

export const App: React.FC = () => {
  const [worlds, setWorlds] = useState<WorldMeta[]>([]);
  const [rulesets, setRulesets] = useState<RulesetsPayload | null>(null);
  const [lexicon, setLexicon] = useState<WorldLexicon | null>(null);
  const [providers, setProviders] = useState<ProviderOption[]>([]);
  const [provider, setProvider] = useState<string>('deepseek');
  const [temperature, setTemperature] = useState<number>(0.82);
  const [fontSize, setFontSize] = useState<number>(15);
  const [lineHeight, setLineHeight] = useState<number>(1.85);
  const [enableChecks, setEnableChecks] = useState<boolean>(true);
  const [pacingSpeed, setPacingSpeed] = useState<'free' | 'normal' | 'fast'>('free');
  const [sessions, setSessions] = useState<Array<{ id: string; title: string; world_name: string; turn_no: number; updated_at: string }>>([]);
  const [active, setActive] = useState<SessionBundle | null>(null);
  const [style, setStyle] = useState<NarrativeStyle>('lightnovel');
  const [theme, setTheme] = useState<ReadingTheme>('darkgold');
  const [input, setInput] = useState('');
  const [mode, setMode] = useState<'action' | 'intent'>('action');
  const [busy, setBusy] = useState(false);
  const [stageLabel, setStageLabel] = useState('');
  const [streamingText, setStreamingText] = useState('');
  const [liveCheck, setLiveCheck] = useState<CheckResult | null>(null);
  const [errorMsg, setErrorMsg] = useState('');

  const [drawerTab, setDrawerTab] = useState<DrawerTab>('map');
  const [hudMobileOpen, setHudMobileOpen] = useState(false);
  const [drawerMobileOpen, setDrawerMobileOpen] = useState(false);

  const [authChecked, setAuthChecked] = useState(false);
  const [authRequired, setAuthRequired] = useState(false);
  const [authenticated, setAuthenticated] = useState(true);
  const [authPassword, setAuthPassword] = useState('');
  const [authBusy, setAuthBusy] = useState(false);

  const refreshLobby = async () => {
    const [w, s, h, r] = await Promise.all([fetchWorlds(), fetchSessions(), fetchHealth(), fetchRulesets()]);
    setWorlds(w);
    setSessions(s);
    setProviders(h.providers || []);
    setRulesets(r);
  };

  useEffect(() => {
    fetchAuthStatus()
      .then((st) => {
        setAuthRequired(st.auth_required);
        setAuthenticated(st.authenticated);
        setAuthChecked(true);
        if (!st.auth_required || st.authenticated) {
          return refreshLobby();
        }
      })
      .catch((e) => {
        setAuthChecked(true);
        setErrorMsg(String(e));
      });
  }, []);

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authPassword.trim() || authBusy) return;
    setAuthBusy(true);
    setErrorMsg('');
    try {
      await loginWithPassword(authPassword.trim());
      setAuthenticated(true);
      setAuthPassword('');
      await refreshLobby();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setAuthBusy(false);
    }
  };

  const handleLogout = async () => {
    await logoutAccess();
    setActive(null);
    setAuthenticated(false);
  };

  useEffect(() => {
    document.body.setAttribute('data-theme', theme);
  }, [theme]);

  // 1.0 Desktop Hotkeys: press 1-4 (outside input/textarea) to pick latest turn's action option
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!active || busy) return;
      const tag = (e.target as HTMLElement | null)?.tagName || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const idx = ['1', '2', '3', '4'].indexOf(e.key);
      if (idx < 0) return;
      const latest = active.turns[active.turns.length - 1];
      const opt = latest?.options?.[idx];
      if (opt) {
        e.preventDefault();
        void sendTurn(active, opt, 'action');
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [active, busy]);

  useEffect(() => {
    if (!active?.id) {
      setLexicon(null);
      return;
    }
    fetchWorldLexicon(active.id)
      .then((res) => setLexicon(res.lexicon))
      .catch(() => {});
  }, [active?.id]);

  const sendTurn = async (session: SessionBundle, text: string, turnMode: 'action' | 'intent') => {
    if (busy) return;
    setBusy(true);
    setErrorMsg('');
    setStreamingText('');
    setLiveCheck(null);
    setStageLabel('连接引擎…');

    let accumulated = '';
    try {
      await streamTurn(
        session.id,
        {
          input: text,
          mode: turnMode,
          style,
          temperature,
          enable_checks: enableChecks,
          pacing_speed: pacingSpeed,
          provider,
        },
        {
          onStage: (lbl) => setStageLabel(lbl),
          onCheck: (chk) => setLiveCheck(chk),
          onDelta: (delta) => {
            accumulated += delta;
            setStreamingText(accumulated);
          },
          onDone: (payload) => {
            setActive((prev) =>
              prev
                ? {
                    ...prev,
                    turn_no: payload.turn_no,
                    state: payload.state,
                    npcs: payload.npcs,
                    clocks: payload.clocks,
                    turns: [
                      ...prev.turns,
                      {
                        turn_no: payload.turn_no,
                        mode: payload.mode,
                        player_input: payload.player_input,
                        event: (payload.event as TurnRecord['event']) || {
                          check: payload.check,
                          emotional_beat: payload.emotional_beat,
                        },
                        narrative: payload.narrative,
                        options: payload.options,
                        deltas: payload.deltas,
                      },
                    ],
                  }
                : prev,
            );
            setStreamingText('');
            setStageLabel('');
            setLiveCheck(null);
          },
          onError: (msg) => {
            setErrorMsg(msg);
            if (text !== '开始第一章') setInput(text);
          },
        },
      );
    } catch (e) {
      setErrorMsg(`连线异常（已保留你的输入）：${String(e)}`);
      if (text !== '开始第一章') setInput(text);
    } finally {
      setBusy(false);
    }
  };

  const handleSessionReady = async (bundle: SessionBundle, autoStart: boolean) => {
    setActive(bundle);
    if (autoStart && bundle.turns.length === 0) {
      await sendTurn(bundle, '开始第一章', 'action');
    }
  };

  const handleLoadSession = async (id: string) => {
    const bundle = await fetchSession(id);
    setActive(bundle);
    setStyle(bundle.narrative_style || 'webnovel');
  };

  const handleSendInput = () => {
    if (!active || !input.trim()) return;
    const text = input.trim();
    const curMode = mode;
    setInput('');
    if (curMode === 'intent') setMode('action');
    void sendTurn(active, text, curMode);
  };

  const handleRollback = async () => {
    if (!active || busy || active.turns.length <= 1) return;
    const updated = await rollbackSession(active.id);
    setActive(updated);
  };

  const handleEditTurn = async (turnNo: number, newText: string) => {
    if (!active) return;
    await editTurnNarrative(active.id, turnNo, newText);
    setActive((prev) =>
      prev
        ? { ...prev, turns: prev.turns.map((t) => (t.turn_no === turnNo ? { ...t, narrative: newText } : t)) }
        : prev,
    );
  };

  const handleNpcLock = async (npcId: string, lock: 'none' | 'profile' | 'full') => {
    if (!active) return;
    await updateNpcLock(active.id, npcId, lock);
    setActive((prev) =>
      prev ? { ...prev, npcs: prev.npcs.map((n) => (n.id === npcId ? { ...n, lock_level: lock } : n)) } : prev,
    );
  };

  const handleAddItem = async (name: string, category: string, description: string) => {
    if (!active) return;
    const res = await mutateInventory(active.id, { action: 'add', name, category, description, quantity: 1 });
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleToggleEquip = async (item: InventoryItem) => {
    if (!active) return;
    const res = await mutateInventory(active.id, { action: 'toggle_equip', item_id: item.id, name: item.name });
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleAddSkill = async (name: string, category: string, description: string) => {
    if (!active) return;
    const res = await mutateSkills(active.id, { action: 'add', name, category, description });
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleToggleSkillActive = async (name: string) => {
    if (!active) return;
    const res = await mutateSkills(active.id, { action: 'toggle_active', name });
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleMemoryAction = async (payload: { kind: 'pin_add' | 'pin_del' | 'lore_add' | 'lore_del'; id?: string; name?: string; keywords?: string[]; text?: string }) => {
    if (!active) return;
    const res = await mutateMemory(active.id, payload);
    setActive((prev) => (prev ? { ...prev, intent: res.intent } : prev));
  };

  const handleSwitchRuleset = async (rulesetId: string) => {
    if (!active) return;
    const res = await switchSessionRuleset(active.id, rulesetId);
    setActive((prev) => (prev ? { ...prev, intent: res.intent, state: res.state } : prev));
  };

  const handleManualRoll = async (payload: {
    kind: 'check' | 'dice' | 'san' | 'death_save' | 'compel' | 'flashback' | 'spend_luck' | 'spend_inspiration' | 'push_roll';
    formula?: string;
    action?: string;
    attr?: string;
    skill?: string;
    use_talent?: boolean;
    dc?: number;
    advantage?: 'normal' | 'advantage' | 'disadvantage';
    devils_bargain?: boolean;
  }) => {
    if (!active) throw new Error('无活动会话');
    const res = await manualRoll(active.id, payload);
    setActive((prev) => (prev ? { ...prev, state: res.state, clocks: res.clocks || prev.clocks } : prev));
    return res.result;
  };

  const handleSpendStatPoint = async (attr: string) => {
    if (!active) return;
    const res = await spendStatPoint(active.id, attr);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleRest = async (kind: 'short' | 'long') => {
    if (!active) return [];
    const res = await campRest(active.id, kind);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
    return res.recovered || [];
  };

  const handleDebugMutate = async (payload: { action: string; key?: string; value?: number; text?: string }) => {
    if (!active) return;
    const res = await debugMutate(active.id, payload);
    setActive((prev) => (prev ? { ...prev, state: res.state, clocks: res.clocks } : prev));
  };

  const handleUpdateProfile = async (payload: {
    alignment?: string;
    high_concept?: string;
    flaw?: string;
    ideal?: string;
    bond?: string;
    backstory?: string;
    weather?: string;
    period?: string;
    toggle_party_npc?: string;
  }) => {
    if (!active) return;
    const res = await updateProfile(active.id, payload);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleExportJson = () => {
    if (!active) return;
    const blob = new Blob([JSON.stringify(active, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `wuji_v2_${active.id}.json`;
    a.click();
  };

  const handleExportNovel = async () => {
    if (!active) return;
    const md = await exportNovelMarkdown(active.id);
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${active.title || 'wuji_novel'}.md`;
    a.click();
  };

  const handleForkSave = async () => {
    if (!active || busy) return;
    const forked = await forkSession(active.id, `分支@T${active.turn_no + 1}`);
    setActive(forked);
    void refreshLobby();
  };

  const handleGeneratePerks = async (count: number) => {
    if (!active) return;
    const res = await generatePerks(active.id, count, provider);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handlePickPerk = async (index: number) => {
    if (!active) return;
    const res = await pickPerk(active.id, index);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleOpenShop = async (count: number) => {
    if (!active) return;
    const res = await openShop(active.id, count, provider);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleBuyShopItem = async (itemId: string, bargain: boolean) => {
    if (!active) return '';
    const res = await buyShopItem(active.id, itemId, bargain);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
    const bNote = res.bargain_check
      ? `（议价${res.bargain_check.success ? '成功享8折' : '失败原价'}）`
      : '';
    return `✓ 购入成功，花费 ${res.paid} ${res.currency_key}${bNote}`;
  };

  const handleCraftItems = async (itemIds: string[], goal: string) => {
    if (!active) return { name: '' };
    const res = await craftItems(active.id, itemIds, goal, provider);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
    return res.forged;
  };

  const handleSummarizeChapter = async (interval: number) => {
    if (!active) return;
    const res = await summarizeChapter(active.id, interval, provider);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleAddClue = async (title: string, detail: string) => {
    if (!active) return;
    const res = await addClue(active.id, title, detail);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleDeduceClues = async (clueIds: string[], hypothesis: string) => {
    if (!active) return { title: '', conclusion: '' };
    const res = await deduceClues(active.id, clueIds, hypothesis, provider);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
    return res.deduction;
  };

  const handleClaimLoot = async () => {
    if (!active) return;
    const res = await claimLoot(active.id);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleTravelNode = async (nodeName: string) => {
    if (!active || busy) return;
    try {
      const tr = await rollTravel(active.id, nodeName);
      const ev = tr.event;
      void sendTurn(
        active,
        `我动身前往「${nodeName}」【路途事件：${ev.label} — ${ev.prompt_note}】`,
        'action',
      );
    } catch {
      void sendTurn(active, `我动身前往「${nodeName}」，沿途保持戒备并观察当地动静`, 'action');
    }
  };

  const handleEvaluateEnding = async () => {
    if (!active) return;
    const res = await evaluateEnding(active.id, provider);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleTickWorld = async () => {
    if (!active) return;
    const res = await tickLivingWorld(active.id, provider);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleAddCalendar = async (title: string, triggerDay: number, location: string) => {
    if (!active) return;
    const res = await mutateCalendar(active.id, { action: 'add', title, trigger_day: triggerDay, location });
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleUpdateHaven = async (payload: { name?: string; add_facility?: string; upgrade?: boolean }) => {
    if (!active) return;
    const res = await updateHaven(active.id, payload);
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleAddRelation = async (a: string, b: string, kind: string) => {
    if (!active) return;
    const res = await addNpcRelation(active.id, { a, b, kind });
    setActive((prev) => (prev ? { ...prev, state: res.state } : prev));
  };

  const handleUpdateMechanics = async (payload: { solo_mode?: boolean; clue_board?: boolean; travel_encounters?: boolean; post_combat_loot?: boolean; auto_chapter_interval?: number; world_sim_interval?: number }) => {
    if (!active) return;
    const res = await updateMechanics(active.id, payload);
    setActive((prev) => (prev ? { ...prev, intent: res.intent } : prev));
  };

  const handleExportModule = async () => {
    if (!active) return;
    const mod = await exportCampaignModule(active.id);
    const blob = new Blob([JSON.stringify(mod, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `wuji_module_${active.world_id}_${active.id}.json`;
    a.click();
  };

  const openDockTab = (tab: DrawerTab) => {
    setDrawerTab(tab);
    setHudMobileOpen(false);
    setDrawerMobileOpen(true);
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          无界 RPG 2.0
          <small>{active ? `${active.world_name} · ${active.state.name}` : '三层叙事引擎 · 551 部作品研究库'}</small>
        </div>
        <div className="top-controls">
          <select value={style} onChange={(e) => setStyle(e.target.value as NarrativeStyle)} title="叙事文风">
            <option value="lightnovel">🌸 轻小说流</option>
            <option value="webnovel">🔥 网文爽感流</option>
            <option value="theater">🎭 剧场对白流</option>
            <option value="realistic">📜 写实白描</option>
          </select>
          <select value={theme} onChange={(e) => setTheme(e.target.value as ReadingTheme)} title="护眼配色">
            <option value="darkgold">暗金</option>
            <option value="bamboo">青竹</option>
            <option value="sakura">淡樱</option>
            <option value="parchment">浅黄纸本</option>
          </select>
          {active && (
            <>
              <button className="btn" disabled={busy} onClick={handleForkSave} title="复制当前进度为平行存档 (S/L)">
                🌿 分支存档
              </button>
              <button className="btn" disabled={busy || active.turns.length <= 1} onClick={handleRollback}>
                ↩ 撤销
              </button>
              <button className="btn" disabled={busy} onClick={() => { setActive(null); void refreshLobby(); }}>
                ⇄ 返回开局
              </button>
            </>
          )}
          {authRequired && authenticated && (
            <button className="btn" onClick={() => void handleLogout()} title="锁定当前会话">
              🔒 锁定
            </button>
          )}
        </div>
      </header>

      {errorMsg && (
        <div style={{ background: 'rgba(226,120,120,0.16)', color: 'var(--danger)', padding: '6px 16px', fontSize: 12 }}>
          {errorMsg}
        </div>
      )}

      {authChecked && authRequired && !authenticated ? (
        <div className="auth-gate">
          <form className="auth-card" onSubmit={(e) => void handleAuthSubmit(e)}>
            <h2>🔐 无界 RPG 2.0 访问验证</h2>
            <p>当前实例已开启公网访问口令锁。请输入你在服务器配置的访问口令，验证后浏览器会自动保持登录。</p>
            <input
              className="sz-input"
              type="password"
              placeholder="输入访问口令…"
              value={authPassword}
              onChange={(e) => setAuthPassword(e.target.value)}
              autoFocus
            />
            <button className="btn primary" type="submit" disabled={authBusy || !authPassword.trim()}>
              {authBusy ? '验证中…' : '解锁进入'}
            </button>
          </form>
        </div>
      ) : !active ? (
        <SessionZero
          worlds={worlds}
          sessions={sessions}
          narrativeStyle={style}
          onSessionReady={handleSessionReady}
          onLoadSession={handleLoadSession}
        />
      ) : (
        <div className="play-layout">
          <CharacterHud
            worldName={active.world_name}
            turnNo={active.turn_no}
            state={active.state}
            clocks={active.clocks}
            npcs={active.npcs}
            openOnMobile={hudMobileOpen}
            onCloseMobile={() => setHudMobileOpen(false)}
            onOpenSkills={() => openDockTab('skills')}
            onOpenTabletop={() => openDockTab('tabletop')}
            onSpendStatPoint={handleSpendStatPoint}
            onCompanionAssist={(cname, skillDesc) =>
              void sendTurn(
                active,
                `我向队友「${cname}」打了个手势，请对方立刻发动「${skillDesc}」与我默契配合援护当前行动！`,
                'action',
              )
            }
          />
          <main className="story-col" style={{ fontSize, lineHeight }}>
            <StoryStream
              turns={active.turns}
              worldPremise={String(active.intent?.world_premise || '')}
              clearGoal={String(active.intent?.clear_goal || '')}
              mainQuestStep={(active.state.quests || []).find((q) => q.status === 'active')?.next_step || ''}
              streamingText={streamingText}
              stageLabel={stageLabel}
              liveCheck={liveCheck}
              busy={busy}
              onPickOption={(opt) => void sendTurn(active, opt, 'action')}
              onEditTurn={handleEditTurn}
            />
            <ActionBar
              value={input}
              mode={mode}
              busy={busy}
              dailyActions={worlds.find((w) => w.id === active.world_id)?.daily || []}
              onChange={setInput}
              onToggleMode={() => setMode((m) => (m === 'action' ? 'intent' : 'action'))}
              onSend={handleSendInput}
              onQuickSend={(text) => void sendTurn(active, text, 'action')}
            />
            <nav className="bottom-dock" aria-label="游戏功能菜单">
              <button
                type="button"
                className={`dock-btn ${hudMobileOpen ? 'on' : ''}`}
                onClick={() => { setDrawerMobileOpen(false); setHudMobileOpen((v) => !v); }}
              >
                ◈ 角色状态
              </button>
              <button type="button" className={`dock-btn ${drawerTab === 'map' && drawerMobileOpen ? 'on' : ''}`} onClick={() => openDockTab('map')}>
                🗺️ 地图/任务 ({(active.state.map_nodes || []).length || 1})
              </button>
              <button type="button" className={`dock-btn ${drawerTab === 'tabletop' && drawerMobileOpen ? 'on' : ''}`} onClick={() => openDockTab('tabletop')}>
                {active.state.encounter?.active ? '⚔️ 遭遇战!' : '🎲 跑团/骰盘'}
              </button>
              <button type="button" className={`dock-btn ${drawerTab === 'inventory' && drawerMobileOpen ? 'on' : ''}`} onClick={() => openDockTab('inventory')}>
                ▣ 背包 ({active.state.inventory.length})
              </button>
              <button type="button" className={`dock-btn ${drawerTab === 'skills' && drawerMobileOpen ? 'on' : ''}`} onClick={() => openDockTab('skills')}>
                ✦ 技能 ({active.state.skills.length})
              </button>
              <button type="button" className={`dock-btn ${drawerTab === 'npcs' && drawerMobileOpen ? 'on' : ''}`} onClick={() => openDockTab('npcs')}>
                ♟ 人物誌 ({active.npcs.length})
              </button>
              <button type="button" className={`dock-btn ${drawerTab === 'memory' && drawerMobileOpen ? 'on' : ''}`} onClick={() => openDockTab('memory')}>
                🔒 记忆/世界书
              </button>
              <button type="button" className={`dock-btn ${drawerTab === 'events' && drawerMobileOpen ? 'on' : ''}`} onClick={() => openDockTab('events')}>
                ◉ 监视/调试
              </button>
              <button type="button" className={`dock-btn ${drawerTab === 'menu' && drawerMobileOpen ? 'on' : ''}`} onClick={() => openDockTab('menu')}>
                ⚙ 设置
              </button>
            </nav>
          </main>
          <SideDrawer
            sessionId={active.id}
            tab={drawerTab}
            openOnMobile={drawerMobileOpen}
            intent={active.intent}
            onIntentUpdated={(nextIntent) => setActive((prev) => (prev ? { ...prev, intent: nextIntent } : prev))}
            state={active.state}
            rulesets={rulesets}
            lexicon={lexicon}
            inventory={active.state.inventory}
            skills={active.state.skills}
            npcs={active.npcs}
            clocks={active.clocks}
            turns={active.turns}
            providers={providers}
            provider={provider}
            temperature={temperature}
            fontSize={fontSize}
            lineHeight={lineHeight}
            enableChecks={enableChecks}
            pacingSpeed={pacingSpeed}
            busy={busy}
            onChangeTab={setDrawerTab}
            onCloseMobile={() => setDrawerMobileOpen(false)}
            onQuickAction={(text, m) => void sendTurn(active, text, m || 'action')}
            onAddItem={handleAddItem}
            onToggleEquip={handleToggleEquip}
            onAddSkill={handleAddSkill}
            onToggleSkillActive={handleToggleSkillActive}
            onUpdateNpcLock={handleNpcLock}
            onMemoryAction={handleMemoryAction}
            onSwitchRuleset={handleSwitchRuleset}
            onManualRoll={handleManualRoll}
            onRest={handleRest}
            onDebugMutate={handleDebugMutate}
            onUpdateProfile={handleUpdateProfile}
            onChangeProvider={setProvider}
            onChangeTemperature={setTemperature}
            onChangeFontSize={setFontSize}
            onChangeLineHeight={setLineHeight}
            onChangeEnableChecks={setEnableChecks}
            onChangePacingSpeed={setPacingSpeed}
            onRollback={handleRollback}
            onForkSave={handleForkSave}
            onExportNovel={handleExportNovel}
            onExportJson={handleExportJson}
            onGeneratePerks={handleGeneratePerks}
            onPickPerk={handlePickPerk}
            onOpenShop={handleOpenShop}
            onBuyShopItem={handleBuyShopItem}
            onCraftItems={handleCraftItems}
            onSummarizeChapter={handleSummarizeChapter}
            onAddClue={handleAddClue}
            onDeduceClues={handleDeduceClues}
            onClaimLoot={handleClaimLoot}
            onTravelNode={handleTravelNode}
            onEvaluateEnding={handleEvaluateEnding}
            onTickWorld={handleTickWorld}
            onAddCalendar={handleAddCalendar}
            onUpdateHaven={handleUpdateHaven}
            onAddRelation={handleAddRelation}
            onUpdateMechanics={handleUpdateMechanics}
            onExportModule={handleExportModule}
            onBackLobby={() => { setActive(null); void refreshLobby(); }}
          />
        </div>
      )}
    </div>
  );
};
