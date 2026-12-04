import type { AnchorCard, CheckResult, ClockEntry, GameState, ManualRollResult, NarrativeStyle, NpcEntry, RulesetsPayload, SessionBundle, WorldLexicon, WorldMeta } from '../types/game';

export interface ProviderOption {
  id: string;
  label: string;
  default_model: string;
  configured: boolean;
}

export async function fetchHealth(): Promise<{ providers: ProviderOption[]; research_works: number }> {
  const r = await fetch('/api/v2/health');
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function fetchAuthStatus(): Promise<{ auth_required: boolean; authenticated: boolean }> {
  const r = await fetch('/api/v2/auth/status');
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function loginWithPassword(password: string): Promise<{ ok: boolean; auth_required: boolean; token: string }> {
  const r = await fetch('/api/v2/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password }),
  });
  if (!r.ok) {
    const msg = await r.json().catch(() => ({}));
    throw new Error(msg.detail || `HTTP ${r.status}`);
  }
  return r.json();
}

export async function logoutAccess(): Promise<void> {
  await fetch('/api/v2/auth/logout', { method: 'POST' });
}

export async function fetchWorlds(): Promise<WorldMeta[]> {
  const r = await fetch('/api/v2/worlds');
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function fetchSessions(): Promise<Array<{ id: string; title: string; world_name: string; turn_no: number; updated_at: string }>> {
  const r = await fetch('/api/v2/sessions');
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function fetchSession(id: string): Promise<SessionBundle> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(id)}`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export interface OntologyCategory {
  id: string;
  label: string;
  tags: string[];
}

export async function fetchOntology(): Promise<{ categories: OntologyCategory[] }> {
  const r = await fetch('/api/v2/ontology');
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export interface WebnovelBlueprintSummary {
  id: string;
  name: string;
  category?: string;
  region?: string;
  icon: string;
  references: string[];
  summary: string;
  stages?: Record<string, string>;
  linked_works_count?: number;
  linked_works?: Array<{ title: string; region: string; protagonist_role: string; narrative_features: string }>;
  source_titles?: string[];
  atoms?: Record<'golden_fingers' | 'opening_hooks' | 'shuang' | 'obstacles' | 'chapter_hooks' | 'npc_archetypes', string[]>;
  builtin?: boolean;
  usage_count?: number;
}

export async function fetchBlueprints(params?: { q?: string; category?: string; region?: string }): Promise<WebnovelBlueprintSummary[]> {
  const sp = new URLSearchParams();
  if (params?.q) sp.set('q', params.q);
  if (params?.category) sp.set('category', params.category);
  if (params?.region) sp.set('region', params.region);
  const qs = sp.toString();
  const r = await fetch(`/api/v2/blueprints${qs ? `?${qs}` : ''}`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function createCustomBlueprint(payload: {
  name: string;
  category?: string;
  summary?: string;
  references?: string[];
  match_tags?: string[];
  buildup?: string;
  obstacle?: string;
  payoff?: string;
  upgrade?: string;
}): Promise<WebnovelBlueprintSummary> {
  const r = await fetch('/api/v2/blueprints', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function deleteCustomBlueprint(id: string): Promise<{ ok: boolean }> {
  const r = await fetch(`/api/v2/blueprints/${encodeURIComponent(id)}`, { method: 'DELETE' });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function generateRandomName(worldId: string, worldName = ''): Promise<{ name: string }> {
  const r = await fetch('/api/v2/random-name', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ world_id: worldId, world_name: worldName }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function generateSessionZero(payload: {
  world_id: string;
  world_name?: string;
  preset_id?: string;
  protagonist_name?: string;
  tone?: string;
  selected_tags?: string[];
  narrative_structure?: Record<string, string>;
  world_builder?: Record<string, string>;
  identity_map?: Record<string, string>;
  opening_mode?: string;
  custom_brief?: string;
  entry_mode: 'native' | 'trans' | 'game';
  start_mode?: 'fresh' | 'preset';
  isekai_trope?: string;
  crossing_mode?: 'detailed' | 'fast';
  blueprint_id?: string;
  rating?: string;
  pace: string;
  provider?: string;
}): Promise<{ world_name: string; cards: AnchorCard[]; recipe?: Record<string, string>; warning?: string }> {
  const r = await fetch('/api/v2/session-zero', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function createSession(payload: {
  world_id: string;
  world_name: string;
  custom_brief?: string;
  entry_mode: string;
  start_mode?: 'fresh' | 'preset' | 'qa';
  isekai_trope?: string;
  crossing_mode?: 'detailed' | 'fast';
  blueprint_id?: string;
  tone?: string;
  rating?: string;
  recipe?: Record<string, string>;
  pace: string;
  narrative_style: NarrativeStyle;
  narrative_structure?: Record<string, string>;
  world_builder?: Record<string, string>;
  identity_map?: Record<string, string>;
  selected_tags?: string[];
  custom_attrs?: Record<string, number>;
  solo_mode?: boolean;
  ruleset_id?: string;
  alignment?: string;
  flaw?: string;
  card: AnchorCard;
}): Promise<SessionBundle> {
  const r = await fetch('/api/v2/sessions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function editTurnNarrative(sessionId: string, turnNo: number, narrative: string): Promise<void> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/turns/${turnNo}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ narrative }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
}

export async function rollbackSession(sessionId: string): Promise<SessionBundle> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/rollback`, { method: 'POST' });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function forkSession(sessionId: string, label = ''): Promise<SessionBundle> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/fork`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ label }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function exportNovelMarkdown(sessionId: string): Promise<string> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/export/novel`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.text();
}

export async function updateNpcLock(sessionId: string, npcId: string, lock_level: 'none' | 'profile' | 'full'): Promise<void> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/npcs/${encodeURIComponent(npcId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ lock_level }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
}

export async function mutateSkills(
  sessionId: string,
  payload: { action: 'add' | 'toggle_active'; name: string; category?: string; description?: string },
): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/skills`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function mutateInventory(
  sessionId: string,
  payload: { action: 'add' | 'toggle_equip'; name?: string; item_id?: string; category?: string; quantity?: number; description?: string },
): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/inventory`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export interface StreamHandlers {
  onStage?: (label: string) => void;
  onCheck?: (check: CheckResult) => void;
  onDelta?: (text: string) => void;
  onDone?: (payload: {
    turn_no: number;
    mode: 'action' | 'intent';
    player_input: string;
    narrative: string;
    options: string[];
    deltas: string[];
    check: CheckResult | null;
    emotional_beat: string;
    event?: Record<string, unknown>;
    state: GameState;
    npcs: NpcEntry[];
    clocks: ClockEntry[];
  }) => void;
  onError?: (msg: string) => void;
}

export async function mutateMemory(
  sessionId: string,
  payload: { kind: 'pin_add' | 'pin_del' | 'lore_add' | 'lore_del'; id?: string; name?: string; keywords?: string[]; text?: string },
): Promise<{ intent: Record<string, unknown> }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/memory`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function fetchRulesets(): Promise<RulesetsPayload> {
  const r = await fetch('/api/v2/rulesets');
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function switchSessionRuleset(
  sessionId: string,
  rulesetId: string,
): Promise<{ intent: Record<string, unknown>; state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/ruleset`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ruleset_id: rulesetId }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function manualRoll(
  sessionId: string,
  payload: {
    kind: 'check' | 'dice' | 'san' | 'death_save' | 'compel' | 'flashback' | 'spend_luck' | 'spend_inspiration' | 'push_roll';
    formula?: string;
    action?: string;
    attr?: string;
    skill?: string;
    use_talent?: boolean;
    dc?: number;
    advantage?: 'normal' | 'advantage' | 'disadvantage';
    devils_bargain?: boolean;
    loss_pass?: number;
    loss_fail?: number;
  },
): Promise<{ result: ManualRollResult; state: GameState; clocks?: ClockEntry[] }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/roll`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${r.status}`);
  }
  return r.json();
}

export async function spendStatPoint(sessionId: string, attr: string): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/levelup`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ attr }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function campRest(sessionId: string, kind: 'short' | 'long'): Promise<{ kind: string; recovered: string[]; state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/rest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ kind }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function updateProfile(
  sessionId: string,
  payload: {
    alignment?: string;
    high_concept?: string;
    flaw?: string;
    ideal?: string;
    bond?: string;
    backstory?: string;
    weather?: string;
    period?: string;
    toggle_party_npc?: string;
  },
): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/profile`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function generatePerks(sessionId: string, count: number, provider?: string): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/perks/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ count, provider }),
  });
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${r.status}`);
  }
  return r.json();
}

export async function pickPerk(sessionId: string, index: number): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/perks/pick`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ index }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function openShop(sessionId: string, count: number, provider?: string): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/shop/open`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ count, provider }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function buyShopItem(
  sessionId: string,
  item_id: string,
  bargain: boolean,
): Promise<{ paid: number; currency_key: string; bargain_check?: CheckResult | null; state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/shop/buy`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_id, bargain }),
  });
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${r.status}`);
  }
  return r.json();
}

export async function craftItems(
  sessionId: string,
  item_ids: string[],
  goal: string,
  provider?: string,
): Promise<{ forged: { name: string; trait?: string; description?: string }; state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/craft`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_ids, goal, provider }),
  });
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${r.status}`);
  }
  return r.json();
}

export async function summarizeChapter(sessionId: string, interval: number, provider?: string): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/chapters/summarize`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ interval, provider }),
  });
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${r.status}`);
  }
  return r.json();
}

export async function addClue(sessionId: string, title: string, detail: string): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/clues/add`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, detail }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function deduceClues(
  sessionId: string,
  clue_ids: string[],
  hypothesis: string,
  provider?: string,
): Promise<{ check: CheckResult; deduction: { title: string; conclusion: string; xp_reward: number }; state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/clues/deduce`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ clue_ids, hypothesis, provider }),
  });
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${r.status}`);
  }
  return r.json();
}

export async function claimLoot(sessionId: string): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/loot/claim`, { method: 'POST' });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function rollTravel(sessionId: string, target_name: string): Promise<{ event: { kind: string; label: string; prompt_note: string } }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/travel`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target_name }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function evaluateEnding(sessionId: string, provider?: string): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/ending/evaluate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ provider }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function updateMechanics(
  sessionId: string,
  payload: {
    solo_mode?: boolean;
    clue_board?: boolean;
    travel_encounters?: boolean;
    post_combat_loot?: boolean;
    auto_chapter_interval?: number;
    world_sim_interval?: number;
  },
): Promise<{ intent: Record<string, unknown> }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/mechanics`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function tickLivingWorld(sessionId: string, provider?: string): Promise<{ deltas: string[]; state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/world/tick`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ provider }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function fetchWorldLexicon(sessionId: string): Promise<{ lexicon: WorldLexicon; state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/world/lexicon`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function mutateCalendar(
  sessionId: string,
  payload: { action: 'add' | 'complete'; id?: string; title?: string; trigger_day?: number; location?: string; desc?: string },
): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/world/calendar`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function updateHaven(
  sessionId: string,
  payload: { name?: string; note?: string; add_facility?: string; upgrade?: boolean },
): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/world/haven`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function addNpcRelation(
  sessionId: string,
  payload: { a: string; b: string; kind: string },
): Promise<{ state: GameState }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/world/relations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function exportCampaignModule(sessionId: string): Promise<Record<string, unknown>> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/export/module`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function importCampaignModule(module: Record<string, unknown>): Promise<SessionBundle> {
  const r = await fetch('/api/v2/sessions/import-module', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ module }),
  });
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${r.status}`);
  }
  return r.json();
}

export async function debugMutate(
  sessionId: string,
  payload: { action: string; key?: string; value?: number; text?: string },
): Promise<{ state: GameState; clocks: ClockEntry[] }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/debug-mutate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function streamTurn(
  sessionId: string,
  req: {
    input: string;
    mode: 'action' | 'intent';
    style: NarrativeStyle;
    temperature?: number;
    enable_checks?: boolean;
    pacing_speed?: 'free' | 'normal' | 'fast';
    provider?: string;
  },
  handlers: StreamHandlers,
): Promise<void> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/turn/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  });
  if (!r.ok || !r.body) {
    throw new Error(`HTTP ${r.status}`);
  }
  const reader = r.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buf = '';
  let currentEvent = 'message';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const lines = buf.split('\n');
    buf = lines.pop() || '';
    for (const rawLine of lines) {
      const line = rawLine.trimEnd();
      if (!line) {
        currentEvent = 'message';
        continue;
      }
      if (line.startsWith('event:')) {
        currentEvent = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        const data = JSON.parse(line.slice(5).trim());
        if (currentEvent === 'stage') handlers.onStage?.(data.label || '');
        else if (currentEvent === 'check') handlers.onCheck?.(data);
        else if (currentEvent === 'delta') handlers.onDelta?.(data.text || '');
        else if (currentEvent === 'done') handlers.onDone?.(data);
        else if (currentEvent === 'error') handlers.onError?.(data.message || '回合失败');
      }
    }
  }
}

export interface StyleExemplar {
  id: string;
  name: string;
  style: string;
  scene: string;
  tags: string[];
  rhythm: string[];
  sample: string;
  builtin?: boolean;
}

export async function fetchStyleLibrary(): Promise<{ items: StyleExemplar[] }> {
  const r = await fetch('/api/v2/styles');
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function createCustomStyle(payload: {
  name: string;
  sample: string;
  style?: string;
  scene?: string;
  tags?: string[];
  rhythm?: string[];
}): Promise<{ ok: boolean; item: StyleExemplar; items: StyleExemplar[] }> {
  const r = await fetch('/api/v2/styles', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function deleteCustomStyle(styleId: string): Promise<{ ok: boolean; items: StyleExemplar[] }> {
  const r = await fetch(`/api/v2/styles/${encodeURIComponent(styleId)}`, { method: 'DELETE' });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export async function bindSessionStyle(
  sessionId: string,
  payload: { style_exemplar_id?: string; custom_style_name?: string; custom_style_sample?: string },
): Promise<{ ok: boolean; intent: Record<string, unknown> }> {
  const r = await fetch(`/api/v2/sessions/${encodeURIComponent(sessionId)}/style-exemplar`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
