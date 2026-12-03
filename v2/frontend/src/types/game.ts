export interface WorldMeta {
  id: string;
  name: string;
  family: string;
  color: string;
  skill_label: string;
  card: { icon?: string; description?: string; tag?: string };
  presets: Array<{ id: string; name: string; note?: string }>;
  daily?: string[];
  schema?: { attrs: string[]; res: Record<string, number>; currency: string; currency_amt: number };
}

export interface InventoryItem {
  id: string;
  name: string;
  category: string;
  quantity: number;
  equipped?: boolean;
  check_bonus?: number;
  armor?: number;
  trait?: string;
  description?: string;
}

export interface SkillEntry {
  name: string;
  category: string;
  realm: string;
  proficiency: number;
  coefficient: number;
  active?: boolean;
  improve_tick?: boolean;
  description?: string;
}

export interface NpcEntry {
  id: string;
  name: string;
  role: string;
  speaking_style: string;
  micro_status: string;
  attitude: number;
  lock_level: 'none' | 'profile' | 'full';
  knows: string[];
  memoir: string;
  updated_turn: number;
}

export interface ClockEntry {
  name: string;
  size: number;
  filled: number;
}

export interface CheckResult {
  action: string;
  attr: string;
  attr_value: number;
  skill?: string;
  skill_bonus?: number;
  talent?: string;
  talent_bonus?: number;
  die: number;
  total: number;
  dc: number;
  outcome: string;
  success: boolean;
  equip_bonus?: number;
  opposed?: {
    npc_name: string;
    npc_die: number;
    npc_total: number;
    margin: number;
    won: boolean;
    crushing: boolean;
  };
}

export interface AnchorCard {
  id: string;
  title: string;
  protagonist_name: string;
  identity: string;
  location: string;
  world_premise?: string;
  clear_goal?: string;
  opening_hook: string;
  starting_items: InventoryItem[];
  currency_name: string;
  currency_amount: number;
  talent: string;
  skill: SkillEntry;
  npc: { name: string; role: string; speaking_style: string; micro_status: string };
  hidden_endings: string[];
  research_basis: string;
}

export interface MapNode {
  id: string;
  name: string;
  desc: string;
  danger: '安全' | '警戒' | '危险';
  visited: boolean;
  connected_to: string[];
}

export interface QuestEntry {
  id: string;
  title: string;
  kind: string;
  status: 'active' | 'done' | 'failed';
  next_step: string;
  stages?: string[];
}

export interface ClueEntry {
  id: string;
  title: string;
  detail: string;
  turn_no?: number;
}

export interface PendingLoot {
  encounter_name: string;
  currency_key: string;
  currency_amount: number;
  xp_gain: number;
  items: InventoryItem[];
}

export interface CampaignEnding {
  ending_title: string;
  ending_grade: string;
  epilogue: string;
  character_fates: Array<{ name: string; fate: string }>;
  achievements: string[];
}

export interface WorldEventEntry {
  title: string;
  stage: string;
  progress: number;
  max_stage: number;
  impact?: string;
}

export interface WorldNewsEntry {
  id: string;
  turn_no: number;
  headline: string;
  detail: string;
  caused_by_player: boolean;
}

export interface MechanicsConfig {
  solo_mode?: boolean;
  clue_board?: boolean;
  travel_encounters?: boolean;
  post_combat_loot?: boolean;
  auto_chapter_interval?: number;
  world_sim_interval?: number;
}

export interface FactionEntry {
  name: string;
  rep: number;
  note?: string;
}

export interface EncounterEnemy {
  name: string;
  hp: number;
  max_hp: number;
  stance: string;
  intent: string;
}

export interface EncounterState {
  active: boolean;
  name: string;
  round: number;
  enemies: EncounterEnemy[];
  environment: string[];
  action_slots?: string[];
}

export interface TurnMetrics {
  adjudicate_ms?: number;
  write_ms?: number;
  total_ms?: number;
  prompt_chars?: number;
  est_tokens?: number;
  output_chars?: number;
  options_count?: number;
  options_source?: 'writer' | 'adjudicator_fallback' | 'default_fallback' | string;
  provider?: string;
  style?: string;
  temperature?: number;
}

export interface TurnDebug {
  buildup_streak?: number;
  full_clocks?: string[];
  pacing_mode?: string;
  enable_checks?: boolean;
  adjudicator_prompt?: string;
  adjudicator_raw?: string;
  writer_system_prompt?: string;
  writer_last_user?: string;
  pins_count?: number;
  lorebook_total?: number;
  history_messages?: number;
}

export interface RulesetDef {
  id: string;
  name: string;
  short: string;
  badge: string;
  inspired_by: string[];
  dice_core: string;
  summary: string;
  meta_resources: Array<{ key: string; init: number; max: number; desc: string }>;
  action_economy: string;
  check_rules: string[];
}

export interface RulesetsPayload {
  license_notice: string;
  rulesets: RulesetDef[];
  elemental_combos: Array<{ id: string; pair: string; result: string; effect: string }>;
  conditions_zh: Array<{ id: string; name: string; effect: string }>;
  srd: {
    counts: { conditions: number; spells: number; weapons: number; classes: number };
    conditions: Array<{ name: string; desc: string }>;
    spells: Array<{ name: string; level: number; school: string; casting_time: string; range: string; desc: string }>;
    weapons: Array<{ name: string; damage: string; damage_type: string; is_simple: boolean; range: number }>;
    classes: Array<{ name: string; hit_dice: string; desc: string }>;
  };
}

export interface ManualRollResult {
  kind: 'dice' | 'check' | 'san' | 'death_save' | 'compel' | 'flashback';
  ruleset?: string;
  formula?: string;
  rolls?: number[];
  hunger_rolls?: number[];
  mark_xp?: number;
  action: string;
  total: number;
  outcome: string;
  attr?: string;
  attr_value?: number;
  skill?: string;
  skill_bonus?: number;
  talent?: string;
  talent_bonus?: number;
  die?: number;
  dc?: number;
  hard?: number;
  extreme?: number;
  advantage?: string;
  success?: boolean;
  luck_needed?: number;
  luck_spent?: number;
  pushed?: boolean;
  rerolled_by?: string;
  san_before?: number;
  san_after?: number;
  loss?: number;
  bout_of_madness?: boolean;
  symptom?: string;
  bargain_cost?: string;
  skill_ticked?: string;
  death_saves?: { active: boolean; successes: number; failures: number };
}

export interface CharacterProfile {
  alignment?: string;
  high_concept?: string;
  flaw?: string;
  ideal?: string;
  bond?: string;
  backstory?: string;
}

export interface WorldTime {
  day: number;
  period: string;
  weather: string;
}

export interface PerkChoice {
  name: string;
  archetype: string;
  effect: string;
  attr_bonus?: Record<string, number>;
  check_tag?: string;
}

export interface ShopItem {
  id: string;
  name: string;
  category: string;
  price: number;
  check_bonus?: number;
  armor?: number;
  trait?: string;
  description?: string;
}

export interface ActiveShop {
  shop_name: string;
  keeper: string;
  currency_key: string;
  items: ShopItem[];
}

export interface CompanionCard {
  name: string;
  role: string;
  hp: number;
  max_hp: number;
  specialty: string;
  assist_skill: string;
  attitude: number;
  micro_status: string;
}

export interface ChapterSummary {
  chapter_no: number;
  turn_range?: string;
  title: string;
  summary: string;
  count?: number;
}

export interface NpcLifeEntry {
  name: string;
  location: string;
  goal?: string;
  offscreen_action: string;
  updated_turn?: number;
}

export interface PlotThreadEntry {
  id: string;
  kind: '明线' | '暗线';
  title: string;
  progress: number;
  max_progress: number;
  next_beat?: string;
  secret_note?: string;
}

export interface PendingConsequenceEntry {
  id: string;
  cause: string;
  effect: string;
  trigger_turn: number;
  triggered: boolean;
}

export interface WorldLexicon {
  theme_kind: string;
  groups_label: string;
  attention_label: string;
  fame_label: string;
  aura_label: string;
  trust_label: string;
  haven_label: string;
  ambient_label: string;
  calendar_label: string;
  economy_label: string;
  facility_examples?: string;
}

export interface WorldCalendarEntry {
  id: string;
  title: string;
  trigger_day: number;
  location: string;
  desc?: string;
  status: 'upcoming' | 'active' | 'done';
}

export interface HavenState {
  name: string;
  level: number;
  facilities: string[];
  note?: string;
}

export interface GameState {
  name: string;
  identity: string;
  location: string;
  level?: number;
  xp?: number;
  stat_points?: number;
  perk_points?: number;
  attrs: Record<string, number>;
  resources: Record<string, number>;
  resource_caps: Record<string, number>;
  inventory: InventoryItem[];
  skills: SkillEntry[];
  talents: string[];
  status_tags: string[];
  last_check: CheckResult | null;
  death_saves?: { active: boolean; successes: number; failures: number };
  profile?: CharacterProfile;
  world_time?: WorldTime;
  party?: string[];
  companions?: CompanionCard[];
  chronicle?: string[];
  chapters?: ChapterSummary[];
  pending_perks?: PerkChoice[];
  active_shop?: ActiveShop;
  clues?: ClueEntry[];
  loot_pending?: PendingLoot | null;
  ending?: CampaignEnding | null;
  world_events?: WorldEventEntry[];
  world_news?: WorldNewsEntry[];
  world_epithet?: string;
  story_fsm?: {
    phase: string;
    phase_label: string;
    archetype: string;
    cheat_type: string;
    profile_id?: string;
    profile_label?: string;
    auto_loot?: boolean;
    solo_turns_done: number;
    solo_turns_target: number;
    turns_since_reward: number;
    pity_threshold: number;
    potential?: number;
    release_threshold?: number;
    tension?: number;
    beat_mode?: 'scene' | 'sequel';
    narration_duration?: 'scene' | 'summary' | 'ellipsis';
    repeat_streak?: number;
    gacha_pity: number;
    gacha_pulls: number;
    rank_index: number;
    rank_label: string;
    pivot_epoch: number;
    allow_new_npc: boolean;
  };
  world_economy?: { price_multiplier?: number };
  npc_lives?: NpcLifeEntry[];
  plot_threads?: PlotThreadEntry[];
  pending_consequences?: PendingConsequenceEntry[];
  impression?: { fame: number; aura: number; trust: number };
  attention?: { level: number; reason?: string };
  world_calendar?: WorldCalendarEntry[];
  npc_relations?: Array<{ a: string; b: string; kind: string }>;
  haven?: HavenState;
  world_ambient?: { name: string; intensity: number; trend: string; effect?: string };
  map_nodes?: MapNode[];
  quests?: QuestEntry[];
  factions?: FactionEntry[];
  encounter?: EncounterState;
}

export interface TurnRecord {
  turn_no: number;
  mode: 'action' | 'intent';
  player_input: string;
  event?: {
    check?: CheckResult | null;
    passive_check?: { attr: string; total: number; dc: number; label: string };
    surface_combo?: { combo: string; summary: string };
    emotional_beat?: string;
    metrics?: TurnMetrics;
    debug?: TurnDebug;
    event_summary?: string;
    world_reactions?: string;
    hook_seed?: string;
    mutations?: Record<string, unknown>;
    [key: string]: unknown;
  };
  narrative: string;
  options: string[];
  deltas: string[];
  created_at?: string;
}

export interface SessionBundle {
  id: string;
  title: string;
  world_id: string;
  world_name: string;
  pace: string;
  narrative_style: NarrativeStyle;
  turn_no: number;
  intent: Record<string, unknown>;
  state: GameState;
  clocks: ClockEntry[];
  turns: TurnRecord[];
  npcs: NpcEntry[];
}

export type NarrativeStyle = 'lightnovel' | 'webnovel' | 'theater' | 'realistic';
export type ReadingTheme = 'darkgold' | 'bamboo' | 'sakura' | 'parchment';
