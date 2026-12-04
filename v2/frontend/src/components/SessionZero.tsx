import React, { useEffect, useMemo, useState } from 'react';
import { createCustomBlueprint, createSession, deleteCustomBlueprint, fetchBlueprints, fetchOntology, generateRandomName, generateSessionZero, importCampaignModule, type OntologyCategory, type WebnovelBlueprintSummary } from '../api/client';
import type { AnchorCard, NarrativeStyle, SessionBundle, WorldMeta } from '../types/game';

interface Props {
  worlds: WorldMeta[];
  sessions: Array<{ id: string; title: string; world_name: string; turn_no: number; updated_at: string }>;
  narrativeStyle: NarrativeStyle;
  onSessionReady: (session: SessionBundle, autoStart: boolean) => void;
  onLoadSession: (id: string) => void;
}

const TONES = ['随机', '爽快热血', '欢乐搞笑', '温馨日常', '市井烟火', '荒诞喜剧', '严肃正剧', '冷峻现实', '黑色悬疑'];
const RATINGS = [
  { val: '', label: '🎲 默认' },
  { val: '清水向', label: '🌿 清水向' },
  { val: '普通向', label: '⚖️ 普通向' },
  { val: '成熟向', label: '🔥 成熟向' },
  { val: '不设限', label: '🔓 不设限' },
];

const STRUCTURE_AXES: Array<{ key: string; label: string; transOnly?: boolean; options: string[] }> = [
  { key: 'skeleton', label: '主线方向', options: ['随机', '无主线强调', '冒险探索', '经营生活', '争锋上位', '恩怨情仇', '悬疑真相'] },
  { key: 'story_engine', label: '故事发动机', options: ['随机', '职业技艺', '经营建设', '探索解谜', '升级突破', '关系羁绊', '势力博弈', '生存逃亡'] },
  { key: 'growth_mode', label: '成长与爽感', options: ['随机', '凡人稳步积累', '顿悟破境', '智斗布局', '扮猪吃虎', '群像共成长', '满级无敌流'] },
  { key: 'conflict_source', label: '冲突来源', options: ['随机', '资源匮乏与债务', '派系倾轧', '规则异常与灾变', '人心试探与立场冲突', '宿敌追猎', '日常经营波折'] },
  { key: 'relationship', label: '关系结构', options: ['随机', '独行侠', '师徒传承', '欢喜冤家', '过命搭档', '群像小队', '契约共生'] },
  { key: 'info_structure', label: '信息结构', options: ['随机', '明牌爽推', '悬疑伏笔', '认知差与马甲', '规则怪谈解谜', '多线交织'] },
  { key: 'embodiment', label: '存在形态', options: ['随机', '正常人类', '半机械改造', '异族非人', '灵体或寄生', '怪物或器灵'] },
  { key: 'trans_mechanism', label: '穿越机制', transOnly: true, options: ['随机', '游戏停服卷入', '召唤仪式', '魂穿夺舍', '肉身传送', '穿书原作'] },
  { key: 'trans_trigger', label: '穿越触发', transOnly: true, options: ['随机', '倒计时归零', '异常物品触发', '濒死转生', '睡梦跨界', '空间裂缝'] },
  { key: 'ending_direction', label: '结局方向', options: ['随机', '开放沙盒', '登顶称霸', '功成身退', '揭开世界真相', '归乡或破界飞升'] },
];

const WORLD_BUILDER_AXES: Array<{ key: string; label: string; options: string[] }> = [
  { key: '题材大类', label: '题材大类', options: ['不限', '奇幻冒险', '现代都市', '科幻未来', '历史古风', '恐怖悬疑', '后启示录', '赛博朋克', '蒸汽朋克', '日常治愈', '克苏鲁恐惧', '政治博弈'] },
  { key: '魔法等级', label: '魔法等级', options: ['不限', '零魔·纯现实', '低魔·极罕见', '中魔·受限', '高魔·日常', '神魔·神明主导'] },
  { key: '时代背景', label: '时代背景', options: ['不限', '远古/神话', '古代/中世纪', '近代工业', '现代', '近未来', '遥远星际', '架空'] },
  { key: '世界规模', label: '世界规模', options: ['不限', '单城/聚落', '一国/诸侯', '多国大陆', '星系/多元宇宙'] },
  { key: '特殊机制', label: '特殊机制', options: ['不限', '理智值SAN', '规则怪谈', '系统面板', '道德/因果业力', '寿命与代价'] },
];

const OPENING_MODES = ['随机', '平静日常切入', '戏剧性切入', '经典问答建角'];

export const SessionZero: React.FC<Props> = ({ worlds, sessions, narrativeStyle, onSessionReady, onLoadSession }) => {
  const [worldId, setWorldId] = useState<string>('wuxia');
  const [presetId, setPresetId] = useState<string>('');
  const [customName, setCustomName] = useState('');
  const [protagName, setProtagName] = useState('');
  const [tone, setTone] = useState('');
  const [rating, setRating] = useState('');
  const [recipe, setRecipe] = useState<Record<string, string>>({});
  const [openingMode, setOpeningMode] = useState('');
  const [structure, setStructure] = useState<Record<string, string>>({});
  const [worldBuilder, setWorldBuilder] = useState<Record<string, string>>({});
  const [identityMap, setIdentityMap] = useState<Record<string, string>>({});
  const [customAttrs, setCustomAttrs] = useState<Record<string, number>>({ '体魄': 3, '灵巧': 3, '心智': 3, '社交': 3 });
  const [soloMode, setSoloMode] = useState(false);
  const [rulesetId, setRulesetId] = useState('wuji_hybrid');
  const [customBrief, setCustomBrief] = useState('');
  const [entryMode, setEntryMode] = useState<'native' | 'trans' | 'game'>('trans');
  const [startMode, setStartMode] = useState<'fresh' | 'preset'>('fresh');
  const [isekaiTrope, setIsekaiTrope] = useState<string>('underworld');
  const [crossingMode, setCrossingMode] = useState<'detailed' | 'fast'>('detailed');
  const [blueprintId, setBlueprintId] = useState<string>('');
  const [blueprints, setBlueprints] = useState<WebnovelBlueprintSummary[]>([]);
  const [bpCat, setBpCat] = useState<string>('');
  const [bpSearch, setBpSearch] = useState<string>('');
  const [showNewBp, setShowNewBp] = useState(false);
  const [newBpName, setNewBpName] = useState('');
  const [newBpRefs, setNewBpRefs] = useState('');
  const [newBpBuildup, setNewBpBuildup] = useState('');
  const [newBpObstacle, setNewBpObstacle] = useState('');
  const [newBpPayoff, setNewBpPayoff] = useState('');
  const [newBpUpgrade, setNewBpUpgrade] = useState('');
  const [pace, setPace] = useState<'short' | 'medium' | 'long'>('medium');

  const [ontology, setOntology] = useState<OntologyCategory[]>([]);
  const [tagSearch, setTagSearch] = useState('');
  const [tagCat, setTagCat] = useState('');
  const [selectedTags, setSelectedTags] = useState<string[]>([]);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [cards, setCards] = useState<AnchorCard[]>([]);
  const [resolvedWorldName, setResolvedWorldName] = useState('');

  useEffect(() => {
    fetchOntology()
      .then((res) => setOntology(res.categories || []))
      .catch(() => {});
    fetchBlueprints()
      .then((res) => setBlueprints(res || []))
      .catch(() => {});
  }, []);

  const currentWorld = useMemo(() => worlds.find((w) => w.id === worldId), [worlds, worldId]);

  useEffect(() => {
    const attrs = currentWorld?.schema?.attrs || ['体魄', '灵巧', '心智', '社交'];
    setCustomAttrs(Object.fromEntries(attrs.map((a) => [a, 3])));
  }, [worldId, currentWorld?.id]);

  const filteredTags = useMemo(() => {
    const q = tagSearch.trim().toLowerCase();
    const out: Array<{ cat: string; tag: string }> = [];
    for (const c of ontology) {
      if (tagCat && c.id !== tagCat) continue;
      for (const t of c.tags || []) {
        if (!q || t.toLowerCase().includes(q) || c.label.toLowerCase().includes(q)) {
          out.push({ cat: c.label, tag: t });
        }
      }
    }
    return out.slice(0, 60);
  }, [ontology, tagSearch, tagCat]);

  const toggleTag = (t: string) => {
    setSelectedTags((prev) => (prev.includes(t) ? prev.filter((x) => x !== t) : [...prev, t].slice(0, 12)));
  };

  const randomPickTags = () => {
    const all = ontology.flatMap((c) => c.tags || []);
    if (!all.length) return;
    const picked: string[] = [];
    while (picked.length < 5 && picked.length < all.length) {
      const candidate = all[Math.floor(Math.random() * all.length)];
      if (!picked.includes(candidate)) picked.push(candidate);
    }
    setSelectedTags(picked);
  };

  const handleGenerate = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await generateSessionZero({
        world_id: worldId,
        world_name: worldId === '__custom__' ? customName : '',
        preset_id: presetId,
        protagonist_name: protagName,
        tone,
        selected_tags: selectedTags,
        narrative_structure: structure,
        world_builder: worldBuilder,
        identity_map: identityMap,
        opening_mode: openingMode,
        custom_brief: customBrief,
        entry_mode: entryMode,
        start_mode: startMode,
        isekai_trope: entryMode === 'native' ? '' : isekaiTrope,
        crossing_mode: entryMode === 'native' ? 'fast' : crossingMode,
        blueprint_id: blueprintId,
        rating,
        pace,
      });
      setCards(res.cards);
      setRecipe(res.recipe || {});
      setResolvedWorldName(res.world_name);
      if (res.warning) setError(res.warning);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  const handlePickCard = async (card: AnchorCard) => {
    setLoading(true);
    setError('');
    try {
      const bundle = await createSession({
        world_id: worldId,
        world_name: resolvedWorldName || customName || '无界',
        custom_brief: customBrief,
        entry_mode: entryMode,
        start_mode: startMode,
        isekai_trope: entryMode === 'native' ? '' : isekaiTrope,
        crossing_mode: entryMode === 'native' ? 'fast' : crossingMode,
        blueprint_id: blueprintId,
        tone,
        rating,
        recipe,
        pace,
        narrative_style: narrativeStyle,
        narrative_structure: structure,
        world_builder: worldBuilder,
        identity_map: identityMap,
        selected_tags: selectedTags,
        custom_attrs: customAttrs,
        solo_mode: soloMode,
        ruleset_id: rulesetId,
        card,
      });
      onSessionReady(bundle, true);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  const handleQuickQAStart = async () => {
    setLoading(true);
    setError('');
    try {
      const wName = worldId === '__custom__' ? (customName.trim() || '自定义世界') : (currentWorld?.name || '无界');
      const bundle = await createSession({
        world_id: worldId,
        world_name: wName,
        custom_brief: customBrief,
        entry_mode: entryMode,
        start_mode: 'qa',
        isekai_trope: entryMode === 'native' ? '' : isekaiTrope,
        tone,
        rating,
        pace,
        narrative_style: narrativeStyle,
        narrative_structure: structure,
        world_builder: worldBuilder,
        identity_map: identityMap,
        selected_tags: selectedTags,
        custom_attrs: customAttrs,
        solo_mode: soloMode,
        ruleset_id: rulesetId,
        card: {
          id: 'qa_blank',
          title: '自由问答开局',
          protagonist_name: protagName.trim() || '旅人',
          identity: '刚踏入此界的自由新号（由开局问答决定）',
          location: customBrief.trim()
            ? `${wName} · ${customBrief.trim().slice(0, 16)}`
            : (entryMode === 'trans' ? '纯白转生空间 · 起点' : `${wName} · 起点`),
          opening_hook: customBrief.trim() || '一切从简，通过轻松的开局问答决定你想怎么玩。',
          starting_items: [],
          currency_name: '金币',
          currency_amount: 10,
          talent: '',
          skill: { name: '', category: '', realm: '', proficiency: 0, coefficient: 1, description: '' },
          npc: { name: '', role: '', speaking_style: '', micro_status: '' },
          hidden_endings: [],
          research_basis: '初版 1.0 自由问答建角',
        },
      });
      onSessionReady(bundle, true);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  const handleRandomQuickStart = async () => {
    if (!worlds.length || loading) return;
    setLoading(true);
    setError('');
    try {
      const w = worlds[Math.floor(Math.random() * worlds.length)];
      const randTones = ['爽快热血', '欢乐搞笑', '温馨日常', '市井烟火'];
      const pickedTone = randTones[Math.floor(Math.random() * randTones.length)];
      const nativeAttrs = Object.fromEntries((w.schema?.attrs || ['体魄', '灵巧', '心智', '社交']).map((a) => [a, 3]));
      let randName = protagName.trim();
      if (!randName) {
        try {
          const nr = await generateRandomName(w.id, w.name);
          randName = nr.name || '无名客';
        } catch {
          randName = '无名客';
        }
      }
      const bundle = await createSession({
        world_id: w.id,
        world_name: w.name,
        custom_brief: '',
        entry_mode: Math.random() < 0.55 ? 'trans' : 'native',
        start_mode: 'fresh',
        isekai_trope: '',
        tone: pickedTone,
        rating,
        pace,
        narrative_style: narrativeStyle,
        custom_attrs: nativeAttrs,
        solo_mode: soloMode,
        ruleset_id: rulesetId,
        card: {
          id: 'quick_rand',
          title: `${w.name}·随机新号`,
          protagonist_name: randName,
          identity: `刚踏入${w.name}的自由新人`,
          location: `${w.name}·起点`,
          opening_hook: `以${pickedTone}的氛围，从零开始你在${w.name}的全新旅程。`,
          starting_items: [],
          currency_name: w.schema?.currency || '金币',
          currency_amount: w.schema?.currency_amt || 20,
          talent: '',
          skill: { name: '', category: '', realm: '', proficiency: 0, coefficient: 1, description: '' },
          npc: { name: '', role: '', speaking_style: '', micro_status: '' },
          hidden_endings: [],
          research_basis: '1.0 一键随机快速开局',
        },
      });
      onSessionReady(bundle, true);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  const handleImportModuleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setError('');
    try {
      const text = await file.text();
      const mod = JSON.parse(text);
      const bundle = await importCampaignModule(mod);
      onSessionReady(bundle, true);
    } catch (err) {
      setError(`导入模组失败：${String(err instanceof Error ? err.message : err)}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="sz-wrap">
      <h1 className="sz-title">无界 2.0 · Session Zero 开局锚定</h1>
      <p className="sz-sub">从 551 部中日网文/轻小说/漫画研究库与 17 维 688 标签自由组合，10 秒锁定「我是谁、我在哪、兜里有什么、眼前发生什么」。</p>

      {sessions.length > 0 && (
        <div className="hud-box" style={{ marginBottom: 16 }}>
          <h4>▸ 继续已有进度</h4>
          <div className="sz-row" style={{ marginBottom: 0 }}>
            {sessions.slice(0, 6).map((s) => (
              <button key={s.id} className="btn" onClick={() => onLoadSession(s.id)}>
                {s.title} · 第 {s.turn_no + 1} 回合
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="world-grid">
        {worlds.map((w) => (
          <button
            key={w.id}
            type="button"
            className={`world-card ${worldId === w.id ? 'sel' : ''}`}
            onClick={() => { setWorldId(w.id); setPresetId(w.presets?.[0]?.id || ''); }}
          >
            <div>{w.card?.icon || '✦'}</div>
            <div className="w-name">{w.name}</div>
            <div className="w-desc">{w.card?.description || w.family}</div>
          </button>
        ))}
        <button
          type="button"
          className={`world-card ${worldId === '__custom__' ? 'sel' : ''}`}
          onClick={() => { setWorldId('__custom__'); setPresetId(''); }}
        >
          <div>✨</div>
          <div className="w-name">自定义世界</div>
          <div className="w-desc">任意怪奇脑洞设定，自由组合 688 研究库标签</div>
        </button>
      </div>

      {currentWorld && currentWorld.presets.length > 0 && (
        <div className="sz-row">
          <span style={{ fontSize: 12, color: 'var(--dm)' }}>特色玩法：</span>
          {currentWorld.presets.map((p) => (
            <button key={p.id} type="button" className={`btn ${presetId === p.id ? 'primary' : ''}`} onClick={() => setPresetId(p.id)}>
              {p.name}
            </button>
          ))}
        </div>
      )}

      {worldId === '__custom__' && (
        <div className="sz-row">
          <input
            className="sz-input"
            style={{ maxWidth: 260 }}
            placeholder="世界名称（如：倒悬盐海·自动售货机神域）"
            value={customName}
            onChange={(e) => setCustomName(e.target.value)}
          />
          <input
            className="sz-input"
            placeholder="核心设定（如：重力颠倒的盐晶海底城，神明是靠投币运作的古老自动售货机…）"
            value={customBrief}
            onChange={(e) => setCustomBrief(e.target.value)}
          />
        </div>
      )}

      <div className="sz-row">
        <span style={{ fontSize: 12, color: 'var(--dm)' }}>起步方式：</span>
        {([['fresh', '🌱 白板新号（从零成长）'], ['preset', '🎭 预设身份（自带处境）']] as const).map(([val, label]) => (
          <button key={val} type="button" className={`btn ${startMode === val ? 'primary' : ''}`} onClick={() => setStartMode(val)}>
            {label}
          </button>
        ))}
        <span style={{ fontSize: 12, color: 'var(--dm)', marginLeft: 8 }}>叙事尺度：</span>
        {RATINGS.map((r) => (
          <button key={r.val || 'def'} type="button" className={`btn ${rating === r.val ? 'primary' : ''}`} onClick={() => setRating(r.val)}>
            {r.label}
          </button>
        ))}
      </div>

      <div className="sz-row">
        <span style={{ fontSize: 12, color: 'var(--dm)' }}>入场方式：</span>
        {([['native', '🏠 本土土著'], ['trans', '🌀 异世界穿越'], ['game', '🎮 游戏化世界穿越']] as const).map(([val, label]) => (
          <button key={val} type="button" className={`btn ${entryMode === val ? 'primary' : ''}`} onClick={() => setEntryMode(val)}>
            {label}
          </button>
        ))}
        <span style={{ fontSize: 12, color: 'var(--dm)', marginLeft: 8 }}>篇幅：</span>
        {([['short', '短篇'], ['medium', '中篇（含隐藏结局）'], ['long', '长篇连载']] as const).map(([val, label]) => (
          <button key={val} type="button" className={`btn ${pace === val ? 'primary' : ''}`} onClick={() => setPace(val)}>
            {label}
          </button>
        ))}
      </div>

      {entryMode !== 'native' && (
        <>
          <div className="sz-row">
            <span style={{ fontSize: 12, color: 'var(--g)' }}>🌀 穿越节奏：</span>
            {([
              ['detailed', '🌍 详细穿越（从现实世界玩起 · 多回合跨界）'],
              ['fast', '⚡ 直接落地（首回合切入异界/中转）'],
            ] as const).map(([val, label]) => (
              <button key={val} type="button" className={`btn ${crossingMode === val ? 'primary' : ''}`} onClick={() => setCrossingMode(val)}>
                {label}
              </button>
            ))}
          </div>
          <div className="sz-row">
            <span style={{ fontSize: 12, color: 'var(--g)' }}>✨ 经典网文 / 日轻穿越套路：</span>
            {([
              ['underworld', '⚖️ 地府轮回·带记忆投胎 (莽荒纪式)'],
              ['goddess', '🕊️ 面见神明·挑外挂 (美好世界式)'],
              ['summon', '👑 王宫召唤·测废逆袭 (盾勇/退队式)'],
              ['world_voice', '⚡ 世界之声·独有技能 (史莱姆式)'],
              ['game_shutdown', '🎮 停服穿越·真身降临 (骨王式)'],
              ['', '🎲 自由穿越（现实异象跨界）'],
            ] as const).map(([val, label]) => (
              <button key={val || 'free'} type="button" className={`btn ${isekaiTrope === val ? 'primary' : ''}`} onClick={() => setIsekaiTrope(val)}>
                {label}
              </button>
            ))}
          </div>
        </>
      )}

      {blueprints.length > 0 && (() => {
        const cats = Array.from(new Set(blueprints.map((b) => b.category || '通用经典')));
        const qLow = bpSearch.trim().toLowerCase();
        const visibleBps = blueprints.filter((b) => {
          if (bpCat && (b.category || '通用经典') !== bpCat) return false;
          if (qLow) {
            const hay = `${b.name} ${b.category || ''} ${b.summary} ${(b.references || []).join(' ')} ${(b.source_titles || []).join(' ')}`.toLowerCase();
            if (!hay.includes(qLow)) return false;
          }
          return true;
        });
        const activeBp = blueprints.find((b) => b.id === blueprintId);
        return (
          <div className="hud-box" style={{ marginBottom: 14 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
              <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--g)' }}>
                📖 网文蓝图数据库（{blueprints.length} 套 · 基于逐部拆书自底向上聚类，可追溯源作品）
              </span>
              <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <input
                  className="sz-input"
                  style={{ maxWidth: 180, padding: '4px 8px', fontSize: 12 }}
                  placeholder="搜书名/套路（如：诡秘、无限）"
                  value={bpSearch}
                  onChange={(e) => setBpSearch(e.target.value)}
                />
                <button type="button" className="btn" onClick={() => setShowNewBp((v) => !v)}>
                  {showNewBp ? '收起新建' : '＋ 新建蓝图'}
                </button>
              </div>
            </div>
            <div className="sz-row" style={{ marginBottom: 8 }}>
              <button type="button" className={`btn ${bpCat === '' ? 'primary' : ''}`} onClick={() => setBpCat('')}>
                全部 ({blueprints.length})
              </button>
              {cats.map((c) => (
                <button key={c} type="button" className={`btn ${bpCat === c ? 'primary' : ''}`} onClick={() => setBpCat(c)}>
                  {c}
                </button>
              ))}
            </div>
            <div className="sz-row" style={{ marginBottom: activeBp || showNewBp ? 8 : 0 }}>
              <button type="button" className={`btn ${blueprintId === '' ? 'primary' : ''}`} onClick={() => setBlueprintId('')}>
                🎲 自动匹配
              </button>
              {visibleBps.map((bp) => (
                <button
                  key={bp.id}
                  type="button"
                  title={`${bp.references.join(' / ')}：${bp.summary}`}
                  className={`btn ${blueprintId === bp.id ? 'primary' : ''}`}
                  onClick={() => setBlueprintId(bp.id)}
                >
                  {bp.icon} {bp.name}
                  {!bp.builtin && (
                    <span
                      style={{ marginLeft: 6, opacity: 0.7 }}
                      title="删除自定义蓝图"
                      onClick={async (e) => {
                        e.stopPropagation();
                        await deleteCustomBlueprint(bp.id);
                        setBlueprints((prev) => prev.filter((x) => x.id !== bp.id));
                        if (blueprintId === bp.id) setBlueprintId('');
                      }}
                    >
                      ×
                    </span>
                  )}
                </button>
              ))}
            </div>
            {activeBp && (
              <div style={{ fontSize: 12, color: 'var(--dm)', padding: '8px 10px', borderRadius: 8, background: 'rgba(255,255,255,0.03)', border: '1px solid var(--bd)' }}>
                <div style={{ color: 'var(--tx)', fontWeight: 600, marginBottom: 4 }}>
                  {activeBp.icon} {activeBp.name}
                  <span style={{ fontWeight: 400, color: 'var(--dm)', marginLeft: 8 }}>
                    参考：{activeBp.references.join(' / ')} · 关联库内名作 {activeBp.linked_works_count || 0} 部
                  </span>
                </div>
                <div style={{ marginBottom: 4 }}>{activeBp.summary}</div>
                {activeBp.stages && (
                  <div style={{ color: 'var(--g)' }}>
                    四阶循环：{activeBp.stages.buildup} → {activeBp.stages.obstacle} → {activeBp.stages.payoff} → {activeBp.stages.upgrade}
                  </div>
                )}
                {(activeBp.source_titles || []).length > 0 && (
                  <div style={{ marginTop: 4 }}>
                    🔍 拆书来源（{activeBp.source_titles!.length} 部）：{activeBp.source_titles!.map((t) => `《${t}》`).join(' ')}
                  </div>
                )}
                {activeBp.atoms && (
                  <div style={{ marginTop: 4, display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {([
                      ['golden_fingers', '金手指'],
                      ['opening_hooks', '开局钩子'],
                      ['shuang', '爽点'],
                      ['obstacles', '阻力'],
                      ['chapter_hooks', '章末钩子'],
                    ] as const).flatMap(([k, label]) =>
                      (activeBp.atoms?.[k] || []).slice(0, 3).map((v) => (
                        <span key={`${k}-${v}`} className="pill" title={label}>{label}·{v}</span>
                      )),
                    )}
                  </div>
                )}
              </div>
            )}
            {showNewBp && (
              <div style={{ marginTop: 8, padding: 10, borderRadius: 8, background: 'rgba(255,255,255,0.03)', border: '1px solid var(--bd)', display: 'grid', gap: 6 }}>
                <div className="sz-row" style={{ marginBottom: 0 }}>
                  <input className="sz-input" placeholder="蓝图名称（如：克苏鲁锦衣卫查案流）" value={newBpName} onChange={(e) => setNewBpName(e.target.value)} />
                  <input className="sz-input" placeholder="参照作品（逗号分隔，如：诡秘之主,大奉打更人）" value={newBpRefs} onChange={(e) => setNewBpRefs(e.target.value)} />
                </div>
                <div className="sz-row" style={{ marginBottom: 0 }}>
                  <input className="sz-input" placeholder="1. 发育蓄势怎么写（攒资源/查线索/发育）" value={newBpBuildup} onChange={(e) => setNewBpBuildup(e.target.value)} />
                  <input className="sz-input" placeholder="2. 遇阻承压怎么写（强敌/死限/阴谋）" value={newBpObstacle} onChange={(e) => setNewBpObstacle(e.target.value)} />
                </div>
                <div className="sz-row" style={{ marginBottom: 0 }}>
                  <input className="sz-input" placeholder="3. 破局爽点怎么写（底牌/打脸/爆兵）" value={newBpPayoff} onChange={(e) => setNewBpPayoff(e.target.value)} />
                  <input className="sz-input" placeholder="4. 收获换图怎么写（升阶/扩张/新地图）" value={newBpUpgrade} onChange={(e) => setNewBpUpgrade(e.target.value)} />
                </div>
                <div>
                  <button
                    type="button"
                    className="btn primary"
                    onClick={async () => {
                      if (!newBpName.trim()) return;
                      const created = await createCustomBlueprint({
                        name: newBpName.trim(),
                        references: newBpRefs.split(/[,，、\s]+/).filter(Boolean),
                        buildup: newBpBuildup,
                        obstacle: newBpObstacle,
                        payoff: newBpPayoff,
                        upgrade: newBpUpgrade,
                      });
                      const fresh = await fetchBlueprints();
                      setBlueprints(fresh);
                      setBlueprintId(created.id);
                      setShowNewBp(false);
                      setNewBpName(''); setNewBpRefs(''); setNewBpBuildup(''); setNewBpObstacle(''); setNewBpPayoff(''); setNewBpUpgrade('');
                    }}
                  >
                    💾 保存到蓝图数据库
                  </button>
                </div>
              </div>
            )}
          </div>
        );
      })()}

      <details className="hud-box" style={{ marginBottom: 16 }}>
        <summary style={{ cursor: 'pointer', color: 'var(--g)', fontSize: 13, fontWeight: 600 }}>
          🎛️ 完整叙事结构与高级自定义（主线/发动机/爽感/冲突/关系/信息/穿越机制 + 688 研究库标签）
          {(selectedTags.length > 0 || Object.values(structure).some(Boolean)) && (
            <span style={{ marginLeft: 8, fontWeight: 400 }}>
              已定 {Object.values(structure).filter(Boolean).length} 项结构 · {selectedTags.length} 个标签
            </span>
          )}
        </summary>
        <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
          {worldId === '__custom__' && WORLD_BUILDER_AXES.map((ax) => (
            <div key={ax.key} className="sz-row" style={{ marginBottom: 0, gap: 6 }}>
              <span style={{ fontSize: 12, color: 'var(--g)', minWidth: 74 }}>{ax.label}：</span>
              {ax.options.map((opt) => {
                const val = opt === '不限' ? '' : opt;
                return (
                  <button key={opt} type="button" className={`dtab ${(worldBuilder[ax.key] || '') === val ? 'on' : ''}`} onClick={() => setWorldBuilder((prev) => ({ ...prev, [ax.key]: val }))}>
                    {opt}
                  </button>
                );
              })}
            </div>
          ))}

          <div className="sz-row" style={{ marginBottom: 0, gap: 6 }}>
            <span style={{ fontSize: 12, color: 'var(--dm)', minWidth: 74 }}>开局方式：</span>
            {OPENING_MODES.map((om) => {
              const val = om === '随机' ? '' : om;
              return (
                <button key={om} type="button" className={`dtab ${openingMode === val ? 'on' : ''}`} onClick={() => setOpeningMode(val)}>
                  {om}
                </button>
              );
            })}
          </div>

          <div className="sz-row" style={{ marginBottom: 0, gap: 6 }}>
            <span style={{ fontSize: 12, color: 'var(--dm)', minWidth: 74 }}>身份映射：</span>
            {(['现实姓名', '游戏ID', '角色名', '公开化名'] as const).map((k) => (
              <input
                key={k}
                className="sz-input"
                style={{ minWidth: 120, maxWidth: 165, padding: '5px 8px', fontSize: 12 }}
                placeholder={`${k}（可选）`}
                value={identityMap[k] || ''}
                onChange={(e) => setIdentityMap((prev) => ({ ...prev, [k]: e.target.value }))}
              />
            ))}
          </div>

          {STRUCTURE_AXES.filter((ax) => !ax.transOnly || entryMode !== 'native').map((ax) => (
            <div key={ax.key} className="sz-row" style={{ marginBottom: 0, gap: 6 }}>
              <span style={{ fontSize: 12, color: 'var(--dm)', minWidth: 74 }}>{ax.label}：</span>
              {ax.options.map((opt) => {
                const val = opt === '随机' ? '' : opt;
                const active = (structure[ax.key] || '') === val;
                return (
                  <button
                    key={opt}
                    type="button"
                    className={`dtab ${active ? 'on' : ''}`}
                    onClick={() => setStructure((prev) => ({ ...prev, [ax.key]: val }))}
                  >
                    {opt}
                  </button>
                );
              })}
            </div>
          ))}
          <div className="sz-row" style={{ marginBottom: 0 }}>
            <input
              className="sz-input"
              style={{ maxWidth: 200 }}
              placeholder="指定主角姓名（可选）"
              value={protagName}
              onChange={(e) => setProtagName(e.target.value)}
            />
            <span style={{ fontSize: 12, color: 'var(--dm)' }}>基调：</span>
            {TONES.map((tn) => {
              const val = tn === '随机' ? '' : tn;
              return (
                <button key={tn} type="button" className={`btn ${tone === val ? 'primary' : ''}`} onClick={() => setTone(val)}>
                  {tn}
                </button>
              );
            })}
          </div>

          {worldId !== '__custom__' && (
            <input
              className="sz-input"
              placeholder="自由备注（可选：如不要系统面板、从被退婚当天开始、主角是退役机械师…）"
              value={customBrief}
              onChange={(e) => setCustomBrief(e.target.value)}
            />
          )}

          <div className="sz-row" style={{ marginBottom: 0 }}>
            <input
              className="sz-input"
              placeholder="搜索 17 维 688 研究库标签（如：退队、规则怪谈、种田、幕后、器灵…）"
              value={tagSearch}
              onChange={(e) => setTagSearch(e.target.value)}
            />
            <select
              className="btn"
              value={tagCat}
              onChange={(e) => setTagCat(e.target.value)}
            >
              <option value="">全部 17 个维度</option>
              {ontology.map((c) => (
                <option key={c.id} value={c.id}>{c.label} ({c.tags.length})</option>
              ))}
            </select>
            <button type="button" className="btn" onClick={randomPickTags}>🎲 随机 5 标签</button>
            {selectedTags.length > 0 && <button type="button" className="btn" onClick={() => setSelectedTags([])}>清空</button>}
          </div>

          {selectedTags.length > 0 && (
            <div className="pill-row">
              {selectedTags.map((t) => (
                <button key={t} type="button" className="pill" style={{ cursor: 'pointer' }} onClick={() => toggleTag(t)}>
                  ✓ {t} ✕
                </button>
              ))}
            </div>
          )}

          <div className="pill-row" style={{ maxHeight: 140, overflowY: 'auto' }}>
            {filteredTags.map(({ tag }) => {
              const on = selectedTags.includes(tag);
              return (
                <button
                  key={tag}
                  type="button"
                  className={`dtab ${on ? 'on' : ''}`}
                  onClick={() => toggleTag(tag)}
                >
                  {tag}
                </button>
              );
            })}
          </div>
          <div className="sz-row" style={{ marginBottom: 0, gap: 8 }}>
            <span style={{ fontSize: 12, color: 'var(--dm)' }}>自由购点（不设上限）：</span>
            {Object.entries(customAttrs).map(([k, v]) => (
              <span key={k} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, border: '1px solid var(--border)', borderRadius: 6, padding: '2px 6px' }}>
                {k}
                <button type="button" className="edit-btn" style={{ padding: '0 4px' }} onClick={() => setCustomAttrs((p) => ({ ...p, [k]: Math.max(0, p[k] - 1) }))}>-</button>
                <strong>{v}</strong>
                <button type="button" className="edit-btn" style={{ padding: '0 4px' }} onClick={() => setCustomAttrs((p) => ({ ...p, [k]: p[k] + 1 }))}>+</button>
              </span>
            ))}
          </div>

          <div className="sz-row" style={{ marginBottom: 0, gap: 10 }}>
            <span style={{ fontSize: 12, color: 'var(--dm)' }}>初始规则内核：</span>
            <select className="btn" value={rulesetId} onChange={(e) => setRulesetId(e.target.value)}>
              <option value="wuji_hybrid">无界融合 CRPG（推荐）</option>
              <option value="dnd5e">D&D 5e / 博德之门 3</option>
              <option value="coc7e">克苏鲁的召唤 7e (SAN/幸运)</option>
              <option value="pf2e">开拓者 2e (◆◆◆三动作)</option>
              <option value="dos2">神界：原罪 2 (元素地表)</option>
              <option value="pbta">启示录世界 PbtA (2d6)</option>
              <option value="fate">命运 FATE Core (4dF)</option>
              <option value="wod">黑暗世界 V5 (d10失控骰)</option>
              <option value="cyberpunk">赛博朋克 RED (1d10爆骰)</option>
            </select>
            <label style={{ fontSize: 12, color: 'var(--t)', display: 'inline-flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
              <input type="checkbox" checked={soloMode} onChange={(e) => setSoloMode(e.target.checked)} />
              <span>🐺 独行侠模式（不强塞队友）</span>
            </label>
          </div>
        </div>
      </details>

      <div className="sz-row">
        <button type="button" className="btn primary" style={{ padding: '9px 18px', fontSize: 14 }} disabled={loading} onClick={() => void handleQuickQAStart()}>
          {loading ? '正在进入开局问答…' : '☁️ 一切从简 · 直接开局问答（初版 1.0 手感）'}
        </button>
        <button type="button" className="btn" style={{ padding: '9px 14px', fontSize: 13 }} disabled={loading || !worlds.length} onClick={() => void handleRandomQuickStart()}>
          🎲 随机快速开局
        </button>
        <button type="button" className="btn" style={{ padding: '9px 14px', fontSize: 13 }} disabled={loading} onClick={handleGenerate}>
          {loading ? '正在抽样开局卡…' : cards.length ? '🎲 重抽 3 张开局卡' : '✨ 生成 3 张开局锚定卡'}
        </button>
        <label className="btn" style={{ cursor: 'pointer', padding: '9px 14px', fontSize: 13 }}>
          📦 导入跑团模组包 (.json)
          <input type="file" accept=".json" style={{ display: 'none' }} onChange={(e) => void handleImportModuleFile(e)} />
        </label>
      </div>

      {error && <div style={{ color: 'var(--danger)', fontSize: 13, marginBottom: 12 }}>{error}</div>}

      {cards.length > 0 && (
        <div className="anchor-grid">
          {cards.map((c) => (
            <div key={c.id} className="anchor-card">
              <h3>{c.title}</h3>
              <div className="anchor-meta">
                <div><strong>我是谁：</strong>{c.protagonist_name} · {c.identity}</div>
                <div><strong>我在哪：</strong>📍 {c.location}</div>
                {c.world_premise && <div style={{ color: 'var(--t)', marginTop: 2 }}><strong>🌍 世界现状：</strong>{c.world_premise}</div>}
                {c.clear_goal && <div style={{ color: 'var(--g)', marginTop: 2 }}><strong>🎯 眼前目标：</strong>{c.clear_goal}</div>}
                <div><strong>在场人物：</strong>👤 {c.npc?.name}（{c.npc?.role} · {c.npc?.micro_status}）</div>
              </div>
              <div className="anchor-hook">{c.opening_hook}</div>
              <div className="pill-row">
                <span className="pill">★ {c.talent}</span>
                {c.skill?.name && <span className="pill">✦ {c.skill.name}</span>}
                <span className="pill">💰 {c.currency_name} {c.currency_amount}</span>
              </div>
              <div className="anchor-meta">
                <strong>随身物：</strong>{(c.starting_items || []).map((x) => `${x.name}×${x.quantity}`).join('、') || '无'}
              </div>
              <button type="button" className="btn primary" style={{ marginTop: 'auto' }} disabled={loading} onClick={() => handlePickCard(c)}>
                选这张开局 ▶
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
