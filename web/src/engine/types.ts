/**
 * TypeScript mirror of the Python bridge's JSON (h2h/bridge.py, UISpec.md section 5).
 *
 * Keys are snake_case end to end, exactly as Python sends them. Display values (scores,
 * percentiles, handicaps, winners) arrive as text formatted by Python; the UI shows them as
 * they are and never formats or recomputes a number itself.
 */

// --- Envelope ------------------------------------------------------------------------------

export type ErrorCode = "validation" | "tiebreak_required" | "state" | "internal";

export interface BridgeError {
  code: ErrorCode;
  message: string;
  /** Stage 2 only: 0-based archer row (null for the event-wide updating parameters). */
  row?: number | null;
  /** Stage 2 only: the offending form field. */
  field?: Stage2Field;
  /** Teams, Stage 2 only: 0-based member in the team `row` (null: the team's own name). */
  member?: number | null;
}

export type Envelope<T> = { ok: true; data: T } | { ok: false; error: BridgeError };

// --- The event document, schema version 1 (UISpec.md 5.2) ------------------------------------

export type EventStatus = "setup" | "running" | "complete";
export type SetupMode = "simple" | "advanced";

/** A distance and face size: an advanced archer's target, or a simple target saved before Feedback 8. */
export interface LegacyTarget {
  distance_key: string;
  face_cm: number;
}

/** Simple setup's target since Feedback 8 (schema 2): an archeryutils round codename. */
export interface RoundTarget {
  round: string;
}

export type SharedTarget = RoundTarget | LegacyTarget;

export interface ArcherTarget extends LegacyTarget {
  face_type: string;
}

export interface EventSetup {
  /** Furthest stage completed: 0 (new) to 3 (Stage 3 confirmed). */
  stage: 0 | 1 | 2 | 3;
  /** The number of competitors: archers, or teams in a team event. */
  n_archers: number;
  total_arrows: number;
  /** Arrows per pass; in a team event, arrows per archer per pass `k`. */
  n_pass: number;
  /** Feedback 11 (schema 4); absent in test documents of earlier versions (individuals). */
  competitors?: CompetitorKind;
  team_size?: number | null;
  setup_mode: SetupMode;
  shoot_byes: boolean;
  target: SharedTarget;
  update_handicaps: boolean;
  n_lookback: number | null;
  start_weight: number | null;
}

export interface DocumentArcher {
  name: string;
  bowstyle: string;
  handicap: number;
  target: ArcherTarget | null;
}

/** A team of a team event: a name and its members (the archer entries of Stage 2). */
export interface DocumentTeam {
  name: string;
  members: DocumentArcher[];
}

export interface StoredMatch {
  /** Schedule position (as text) -> score. */
  scores: Record<string, number>;
  /** Position of the archer closest to the middle, stored only when it decided the pass. */
  closest: number | null;
}

/** An event's format (Feedback 10, AISpec 5.9). */
export type EventFormat = "round_robin" | "single_match";
export type CompetitorKind = "individual" | "team";
export type MatchSystem = "sets" | "cumulative";

/** The fields every event document has, whatever its format. */
interface DocumentBase {
  /** 4 since Feedback 11; a stored older event is migrated by `validate_document`. */
  schema_version: 1 | 2 | 3 | 4;
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
  revision: number;
  status: EventStatus;
}

/** A round robin document (schema 4 always has `format`; the test documents of earlier versions may not). */
export interface RoundRobinDocument extends DocumentBase {
  format?: "round_robin";
  setup: EventSetup;
  archers: DocumentArcher[];
  /** A team event stores teams in place of archers. */
  teams?: DocumentTeam[];
  /** Schedule position -> index into `archers`; null before Stage 2. */
  assignment: number[] | null;
  /** Pass index (text) -> match index (text) -> stored match. */
  scores: Record<string, Record<string, StoredMatch>>;
  current_pass: number;
}

/** A single match's length settings (`setup.match`). */
export interface MatchSettings {
  system: MatchSystem;
  arrows_per_end: number;
  set_points_to_win: number | null;
  n_ends: number | null;
}

export interface MatchSetup {
  /** Furthest stage completed: 0 (new), 1 (match settings) or 2 (competitors; the match has started). */
  stage: 0 | 1 | 2;
  competitors: CompetitorKind;
  team_size: number | null;
  setup_mode: SetupMode;
  target: SharedTarget;
  /** Null before Stage 1. */
  match: MatchSettings | null;
}

/** One match of a series as stored: inputs only. */
export interface StoredSeriesMatch {
  handicap_mode: "start" | "same" | "updated";
  ends: Record<string, number>[];
  shoot_off: { scores: Record<string, number>; closest: number | null } | null;
}

/** A single match document (Feedback 10). */
export interface SingleMatchDocument extends DocumentBase {
  format: "single_match";
  setup: MatchSetup;
  archers: DocumentArcher[];
  /** A team match stores teams in place of archers. */
  teams?: DocumentTeam[];
  series: StoredSeriesMatch[];
}

export type EventDocument = RoundRobinDocument | SingleMatchDocument;

// --- Command inputs --------------------------------------------------------------------------

/** Values typed into a form: text from an input, or a number from a number input. */
export type FormValue = string | number;

export interface Stage1Form {
  n_archers: FormValue;
  total_arrows: FormValue;
  n_pass: FormValue;
  setup_mode: SetupMode;
  /** Simple setup only: an archeryutils round codename, e.g. "portsmouth". */
  round?: string;
  shoot_byes?: boolean;
  /** Feedback 11: "individual" (the default) or "team"; `n_archers` then counts teams. */
  competitors?: CompetitorKind;
  team_size?: FormValue;
}

export type Stage2Field =
  | "name"
  | "bowstyle"
  | "handicap"
  | "distance"
  | "face_cm"
  | "face_type"
  | "n_lookback"
  | "start_weight";

export interface Stage2Row {
  name: FormValue;
  bowstyle: string;
  handicap: FormValue;
  /** Advanced setup only. */
  distance?: string;
  face_cm?: FormValue;
  face_type?: string;
}

/** A team's Stage 2 row: its name and one row per member. */
export interface TeamRow {
  name: FormValue;
  members: Stage2Row[];
}

export interface UpdatingForm {
  update_handicaps: boolean;
  n_lookback?: FormValue;
  start_weight?: FormValue;
}

export type ExportKind =
  | "leaderboard_csv"
  | "archer_results_csv"
  | "results_pdf"
  | "match_results_csv"
  | "match_report_pdf";
export type CalculatorKind = "indoor" | "outdoor";

// --- Command results -------------------------------------------------------------------------

export interface Option {
  value: string;
  label: string;
}

export interface Options {
  /** Simple setup's rounds, grouped by archeryutils round set. */
  rounds: { group: string; items: Option[] }[];
  /** Round codename -> arrows in the round (what choosing it puts in Total arrows). */
  round_arrows: Record<string, number>;
  distance_groups: { group: "Metric" | "Imperial"; items: Option[] }[];
  face_sizes: number[];
  advanced_face_sizes: number[];
  face_types: Option[];
  bowstyles: string[];
  min_handicap: number;
  max_handicap: number;
  /** Feedback 11: team size limits and the default arrows per archer per pass. */
  teams: { min_size: number; max_size: number; default_size: number; default_arrows: number };
  /** Feedback 10: the single match length limits and defaults (individuals; teams have their own). */
  match: {
    systems: MatchSystem[];
    min_length: number;
    max_length: number;
    defaults: { arrows_per_end: number; set_points_to_win: number; n_ends: number };
    team_defaults: { arrows_per_end: number; set_points_to_win: number; n_ends: number };
  };
  defaults: {
    n_archers: number;
    total_arrows: number;
    n_pass: number;
    setup_mode: SetupMode;
    shoot_byes: boolean;
    round: string;
    distance_key: string;
    face_cm: number;
    face_type: string;
    n_lookback: number;
  };
  calculator: {
    kinds: CalculatorKind[];
    rounds: Record<CalculatorKind, Option[]>;
    defaults: Record<CalculatorKind, string>;
  };
}

export interface DocumentResult {
  document: EventDocument;
}

/** The single match commands' view of one match (bridge `_single_match_view`). */
export interface MatchRowView {
  number: number;
  label: string;
  scores: string[];
  percentiles: string[];
  /** Set points so far (set system) or running totals (cumulative). */
  running: string[];
  /** Set system: the set points each earned in this set. */
  points: string[] | null;
  winner: number | null;
  decided_by: string | null;
}

export interface ShootOffRowView {
  scores: string[];
  percentiles: string[];
  winner: number;
  decided_by: string;
  closest: number | null;
}

export interface SingleMatchView {
  match_index: number;
  match_number: number;
  n_matches: number;
  is_current: boolean;
  handicap_mode: "start" | "same" | "updated";
  settings: MatchSettings;
  /** "Set" or "End". */
  end_name: string;
  competitors: {
    position: number;
    name: string;
    /** Individuals: the handicap as shown. */
    handicap?: string;
    /** Teams: the members and their handicaps as entered. */
    members?: TeamMember[];
    max_end_score: number;
    max_shoot_off_score: number;
  }[];
  rows: MatchRowView[];
  set_points: [number, number] | null;
  next_entry: { index: number; label: string } | null;
  correctable_index: number | null;
  shoot_off_due: boolean;
  shoot_off: ShootOffRowView | null;
  shoot_off_correctable: boolean;
  decided: boolean;
  winner: number | null;
  /** "sets", "total percentile", "total score" or "shoot-off". */
  decided_by: string | null;
  result_line: string | null;
  /** Text per competitor ("-" for none); null for teams. */
  match_handicaps: string[] | null;
}

export interface SeriesTally {
  wins: [number, number];
  text: string;
}

export interface RematchView {
  available: boolean;
  modes: ("same" | "updated")[];
  handicaps: { same: string[]; updated: string[] } | null;
}

/** `single_match`, and the data every match-changing command returns beside the document. */
export interface SingleMatchData {
  competitors: CompetitorKind;
  match: SingleMatchView;
  tally: SeriesTally;
  rematch: RematchView;
}

export interface SingleMatchResult extends SingleMatchData {
  document: EventDocument;
}

export interface SeriesResults {
  competitors: CompetitorKind;
  tally: SeriesTally;
  matches: SingleMatchView[];
}

/** `match_chart`: a marker is a set ("S1") or the running total ("T"). */
export interface MatchChartCompetitor {
  name: string;
  legend: string;
  markers: { label: string; score: number }[];
}

export interface MatchChartData {
  system: MatchSystem;
  arrows: number;
  competitor_a: MatchChartCompetitor;
  competitor_b: MatchChartCompetitor;
  distribution_a: { x: number; y: number }[];
  distribution_b: { x: number; y: number }[];
  x_min: number;
  x_max: number;
  y_max: number;
}

/** Stage 1 of a single match (`apply_match_setup`). */
export interface MatchSetupForm {
  competitors: CompetitorKind;
  system: MatchSystem | null;
  arrows_per_end: FormValue;
  set_points_to_win?: FormValue;
  n_ends?: FormValue;
  setup_mode: SetupMode;
  round?: string;
}

/** `team_arrows`: the arrows per archer per pass `k` a team event can use. */
export interface TeamArrows {
  /** Ascending; empty when no `k` fits. */
  valid: number[];
  /** The valid `k` nearest the default (the larger of two equally near), null when none is valid. */
  default: number | null;
  /** The default before snapping: 3 for a pair, else 2. */
  default_wanted: number;
  /** `k` (as text) -> passes per team. */
  passes: Record<string, number>;
}

export interface Stage1Result extends DocumentResult {
  /** Teams only: the valid arrows per archer per pass. */
  valid_arrows_per_archer?: number[];
  passes_per_archer: number;
  /** Passes in the schedule (more than passes per archer when byes are sat out). */
  n_passes: number;
}

/** Stage 2's values from Stage 1 (`stage2_info`, the Flask page's route values). */
export interface Stage2Info {
  n_archers: number;
  competitors?: CompetitorKind;
  setup_mode: SetupMode;
  /**
   * The shared target (simple setup). `round_name` is null for a target saved before Feedback 8;
   * `compound_round_name` is the compound version Compound archers shoot, if the round has one.
   */
  target: {
    round_name: string | null;
    compound_round_name: string | null;
    distance_label: string;
    face_cm: number;
    indoor: boolean;
  };
  /** Passes per archer: the start weight's default. */
  default_start_weight: number;
  default_n_lookback: number;
}

export interface Pairings {
  /** Feedback 11: every view command reports the kind of competitors. */
  competitors?: CompetitorKind;
  /** Teams: per schedule position, the team's members with their starting handicaps (text). */
  members?: TeamMember[][];
  passes: {
    pass_number: number;
    /** `b` is null for a bye (the archer shoots alone). */
    matches: { a: string; b: string | null }[];
    sitting_out: string[];
  }[];
  started: boolean;
}

/** A team member as the views show them: the name and the handicap as entered (text). */
export interface TeamMember {
  name: string;
  handicap: string;
}

export interface OverviewMatch {
  index: number;
  names: string[];
  bye: boolean;
  scored: boolean;
  /** "100 - 98", or "-" while unscored. */
  score: string;
  /** "52.1% - 48.0%", or "-". */
  percentiles: string;
  /** A name, or "-" (unscored or a bye). */
  winner: string;
}

export interface Overview {
  competitors?: CompetitorKind;
  /** Teams: members per team, and arrows each shoots in a pass (`n_pass` is the whole team's). */
  team_size?: number;
  arrows_per_archer?: number;
  pass_index: number;
  pass_number: number;
  n_passes: number;
  n_pass: number;
  matches: OverviewMatch[];
  sitting_out: string[];
  scored_count: number;
  match_count: number;
  pass_complete: boolean;
  is_last: boolean;
  event_complete: boolean;
}

/** One row of a pass table (outputs.PassTableRow), all text. */
export interface PassTableRow {
  archer: string;
  score: string;
  percentile: string;
  /** Absent for teams, which have no handicap column. */
  start_handicap?: string;
  handicap?: string;
  /** "Yes", "No", or "-" for a bye. */
  winner: string;
}

export interface MatchView {
  competitors?: CompetitorKind;
  pass_index: number;
  pass_number: number;
  n_passes: number;
  match_index: number;
  bye: boolean;
  archers: {
    position: number;
    name: string;
    max_score: number;
    score: number | null;
    /** Teams only. */
    members?: TeamMember[];
  }[];
  scored: boolean;
  rows: PassTableRow[];
  show_start_handicap: boolean;
  decided_by_closest: boolean;
  closest: number | null;
  next_unscored_match: number | null;
  pass_complete: boolean;
  event_complete: boolean;
}

export interface RecordMatchResult extends DocumentResult {
  match: MatchView;
}

export interface LeaderboardRow {
  archer_index: number;
  rank: string;
  name: string;
  points: string;
  passes_decided: string;
  /** Absent for teams. */
  starting_handicap?: string;
  to_date_handicap?: string;
}

export interface PairwiseRow {
  archer_a: number;
  archer_b: number;
  name_a: string;
  name_b: string;
  wins_a: string;
  wins_b: string;
  draw: boolean;
  /** "Draw" or "<name> wins". */
  result: string;
}

export interface Results {
  competitors?: CompetitorKind;
  leaderboard: LeaderboardRow[];
  pairwise: PairwiseRow[];
  passes: { pass_index: number; pass_number: number; groups: PassTableRow[][] }[];
  completed_passes: number;
  n_passes: number;
  current_pass_number: number;
  event_complete: boolean;
  show_start_handicap: boolean;
}

export interface ArcherResultRow {
  pass_number: string;
  /** A name, or "bye". */
  opponent: string;
  score: string;
  percentile: string;
  start_handicap?: string;
  handicap?: string;
}

export interface ArcherSection {
  archer_index: number;
  name: string;
  total_score: string;
  /** Teams: the members and their starting handicaps, in place of the handicaps below. */
  members?: TeamMember[];
  arrows_shot?: string;
  starting_handicap?: string;
  to_date_handicap?: string;
  rows: ArcherResultRow[];
  average: {
    score: string;
    percentile: string;
    start_handicap?: string;
    handicap?: string;
  } | null;
}

export interface ArcherResults {
  competitors?: CompetitorKind;
  sections: ArcherSection[];
  completed_passes: number;
  n_passes: number;
  show_start_handicap: boolean;
}

export interface ChartArcher {
  name: string;
  legend: string;
  passes: { index: number; score: number }[];
}

/** chart_data.build_pair_chart_data, plotted as it is. */
export interface PairChart {
  archer_a: ChartArcher;
  archer_b: ChartArcher;
  distribution_a: { x: number; y: number }[];
  distribution_b: { x: number; y: number }[];
  x_min: number;
  x_max: number;
  y_max: number;
  current_pass: number;
  /** Scored passes (0-based, ascending) in which the two archers were opponents (Feedback 8). */
  shared_passes: number[];
}

/** One archer of the How it works demo (bridge `maths_demo`). */
export interface DemoArcher {
  handicap: number;
  mean: number;
  /** The mean pass score to one decimal place. */
  mean_text: string;
  distribution: { x: number; y: number }[];
  score: number | null;
  /** A fraction, null without a score. */
  percentile: number | null;
  percentile_text: string | null;
}

/** `maths_demo`: two handicaps on one round, with optional scores. */
export interface MathsDemo {
  round: string;
  n_arrows: number;
  max_score: number;
  x_min: number;
  x_max: number;
  y_max: number;
  a: DemoArcher;
  b: DemoArcher;
  /** Set when both scores are given. */
  winner: "a" | "b" | "tie" | null;
  summary: string | null;
}

export interface ExportFile {
  filename: string;
  mime_type: string;
  encoding: "utf-8" | "base64";
  content: string;
}

export interface CalculatorResult {
  handicap: number;
  /** The handicap as the page shows it, e.g. "49.3". */
  text: string;
}

// --- The command table: name -> payload and result ---------------------------------------------

export interface Commands {
  options: { payload: Record<string, never>; result: Options };
  team_arrows: {
    payload: { total_arrows: FormValue; team_size: FormValue };
    result: TeamArrows;
  };
  new_document: {
    payload: { event_id: string; now_iso: string; format: EventFormat };
    result: EventDocument;
  };
  apply_stage1: { payload: { doc: EventDocument; form: Stage1Form }; result: Stage1Result };
  stage2_info: { payload: { doc: EventDocument }; result: Stage2Info };
  apply_stage2: {
    payload: {
      doc: EventDocument;
      archers: (Stage2Row | TeamRow)[];
      updating: UpdatingForm;
      seed: number;
    };
    result: DocumentResult;
  };
  redraw: { payload: { doc: EventDocument; seed: number }; result: DocumentResult };
  pairings: { payload: { doc: EventDocument }; result: Pairings };
  start_event: { payload: { doc: EventDocument }; result: DocumentResult };
  overview: { payload: { doc: EventDocument }; result: Overview };
  match: { payload: { doc: EventDocument; match_index: number }; result: MatchView };
  record_match: {
    payload: {
      doc: EventDocument;
      match_index: number;
      scores: Record<string, FormValue>;
      closest: number | null;
    };
    result: RecordMatchResult;
  };
  advance: { payload: { doc: EventDocument }; result: DocumentResult };
  results: { payload: { doc: EventDocument }; result: Results };
  archer_results: { payload: { doc: EventDocument }; result: ArcherResults };
  pair_chart: { payload: { doc: EventDocument; a: number; b: number }; result: PairChart };
  export: {
    payload: { doc: EventDocument; kind: ExportKind; now_iso: string };
    result: ExportFile;
  };
  calculator: {
    payload: { kind: CalculatorKind; round_codename: string; compound: boolean; score: FormValue };
    result: CalculatorResult;
  };
  maths_demo: {
    payload: {
      round_codename: string;
      handicap_a: number;
      handicap_b: number;
      n_arrows: number;
      score_a: number | null;
      score_b: number | null;
    };
    result: MathsDemo;
  };
  apply_match_setup: {
    payload: { doc: EventDocument; form: MatchSetupForm };
    result: DocumentResult;
  };
  single_match: { payload: { doc: EventDocument }; result: SingleMatchData };
  record_end: {
    payload: { doc: EventDocument; index: number | null; scores: Record<string, FormValue> };
    result: SingleMatchResult;
  };
  record_shoot_off: {
    payload: {
      doc: EventDocument;
      scores: Record<string, FormValue>;
      closest: number | null;
    };
    result: SingleMatchResult;
  };
  rematch: { payload: { doc: EventDocument; mode: "same" | "updated" }; result: SingleMatchResult };
  series_results: { payload: { doc: EventDocument }; result: SeriesResults };
  match_chart: { payload: { doc: EventDocument; match_index: number }; result: MatchChartData };
  validate_document: { payload: { raw: unknown }; result: EventDocument };
}

export type CommandName = keyof Commands;
export type PayloadOf<C extends CommandName> = Commands[C]["payload"];
export type ResultOf<C extends CommandName> = Commands[C]["result"];
