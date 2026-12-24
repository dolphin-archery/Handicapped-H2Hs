/**
 * All the help text of the app (UISpec.md 7.3, Help; decision D21), in one place so the wording
 * can be reviewed and edited without touching the pages. Plain language, no internal names.
 * Pages read it through `HelpPanel` (the "How to use this page" panel) and `useFieldHelp` (the
 * descriptions under inputs); both show nothing while the Help chip in the header is off.
 */

/** The heading of every help panel. */
export const HELP_TITLE = "How to use this page";

/** One line of a panel's "What each field means" list. */
export interface HelpField {
  name: string;
  text: string;
}

/** The help of one page: what it is for, what to do, and what its fields mean. */
export interface PageHelp {
  /** What the page is for. */
  intro: string;
  /** What to do, in order. */
  steps: string[];
  /** Further steps shown only for team events. */
  teamSteps?: string[];
  /** Steps that replace `steps` for team events, where the whole procedure differs. */
  teamReplaceSteps?: string[];
  /** Further steps shown only in advanced setup. */
  advancedSteps?: string[];
  /** Further steps shown only in advanced setup of a team event, instead of `advancedSteps`. */
  teamAdvancedSteps?: string[];
  /** Fields that appear once per row, so are explained here rather than under every input. */
  fields?: HelpField[];
  /** Extra fields shown only in advanced setup. */
  advancedFields?: HelpField[];
}

/** The pages that have a panel. */
export type HelpPage =
  | "home"
  | "stage1"
  | "matchStage1"
  | "stage2"
  | "matchStage2"
  | "stage3"
  | "pass"
  | "match"
  | "singleMatch"
  | "series"
  | "calculator"
  | "maths";

export const PAGE_HELP: Record<HelpPage, PageHelp> = {
  home: {
    intro:
      "This is the list of your events. Events are saved in this browser only, on this device.",
    steps: [
      "Choose New event, then Round robin (a group of archers or teams who each shoot against every other, one pass at a time) or Single match (two archers or teams in one match, with optional rematches).",
      "To carry on with an event, choose Resume, or Open on its card. It opens where you left off. Once an event has started, its results are under Results in the side menu.",
      "Because nothing is stored on a server, use Download backup on an event card to keep a copy, and Import backup to load one back (for example on another device).",
    ],
  },

  stage1: {
    intro:
      "Stage 1 of 3: set up the event as a whole. Names, bowstyles and handicaps are entered in Stage 2.",
    steps: [
      "Choose whether the competitors are individuals or teams.",
      "Enter how many archers (or teams) take part, and the total number of arrows each shoots (for a team, the whole team's arrows).",
      "Pick the arrows per pass with the slider. A pass is one round of matches in which everyone shoots that many arrows, so the number of passes is the total arrows divided by the arrows per pass (a few more if an odd number of competitors do not shoot byes). Only values that divide the total exactly are offered.",
      "With an odd number, choose whether the competitor with no opponent in a pass still shoots (Yes) or sits that pass out (No).",
      "Choose Simple setup (everyone shoots one standard round, which you pick) or Advanced setup (each archer has their own target face and distance, chosen in Stage 2).",
      "Choose Continue. You can come back and change Stage 1 until the event starts; changing it asks you to confirm and clears Stage 2 and the pairings.",
    ],
    teamSteps: [
      "For teams, also enter the team size (2 to 6). The slider then sets the arrows each archer shoots per pass; the team's arrows per pass are that number times the team size, and the team's scores are the totals of its members' arrows.",
    ],
  },

  matchStage1: {
    intro: "Stage 1 of 2: set up the match. Names, bowstyles and handicaps are entered in Stage 2.",
    steps: [
      "Choose whether the competitors are individuals or teams.",
      "Choose the scoring system. Set system: the match is shot in sets, each set is won by the competitor at the higher percentile of their own score distribution (2 set points, or 1 each for a draw), and the first to reach the set points to win takes the match. Cumulative system: a fixed number of ends is shot, and the match goes to the competitor whose total is at the higher percentile.",
      "Check the length of the match. The boxes start at the usual World Archery values and can be changed (whole numbers from 1 to 30).",
      "Choose Simple setup (both competitors shoot one standard round, which you pick) or Advanced setup (each has their own target face and distance, chosen in Stage 2).",
      "Choose Continue.",
    ],
    teamSteps: [
      "For teams, also enter the team size (2 to 6). Arrows per set or end are counted per archer, and a team's score is the total of its members' arrows.",
    ],
  },

  stage2: {
    intro:
      "Stage 2 of 3: enter who is taking part. Each archer's handicap decides how their score is judged against their own ability, so a weaker and a stronger archer can compete fairly.",
    steps: [
      "Enter a name for each archer. Names must all be different.",
      "Choose each archer's bowstyle and enter their handicap. If you do not know a handicap, open the Handicap calculator to work one out from a recent score.",
      "Choose Continue to see the pairings.",
    ],
    teamReplaceSteps: [
      "Give each team a name. Team names must all be different.",
      "Enter every member's name, bowstyle and handicap. A member's name must not be used twice in the event. If you do not know a handicap, open the Handicap calculator to work one out from a recent score.",
      "Choose Continue to see the pairings.",
    ],
    advancedSteps: [
      "In advanced setup, also choose each archer's target face, face size and distance. You can also switch on Update handicaps during matches: before each pass, an archer's handicap is then moved towards what their recent scores suggest.",
    ],
    teamAdvancedSteps: [
      "In advanced setup, also choose each member's target face, face size and distance. Handicaps stay as entered for the whole event.",
    ],
    fields: [
      { name: "Name", text: "How the archer appears in the pairings, scores and results." },
      {
        name: "Bowstyle",
        text: "Recurve, compound, barebow and so on. Start typing to find it. Compound archers score only the inner ring as 10 where the round has a compound version.",
      },
      {
        name: "Handicap",
        text: "A number from 0 (the strongest) to 150; a lower number means a better archer. It may have decimals.",
      },
    ],
    advancedFields: [
      { name: "Face type", text: "The kind of target face this archer shoots at." },
      { name: "Face size", text: "The diameter of that face, in centimetres." },
      { name: "Distance", text: "How far this archer shoots from the target." },
    ],
  },

  matchStage2: {
    intro:
      "Stage 2 of 2: enter the two competitors. Each handicap decides how a score is judged against that competitor's own ability, so a weaker and a stronger archer can compete fairly.",
    steps: [
      "Enter both names (they must be different), choose each bowstyle and enter each handicap. If you do not know a handicap, open the Handicap calculator.",
      "Choose Start match to go to scoring.",
    ],
    teamReplaceSteps: [
      "Give each team a name (the two names must be different).",
      "Enter every member's name, bowstyle and handicap. A member's name must not be used twice. If you do not know a handicap, open the Handicap calculator.",
      "Choose Start match to go to scoring.",
    ],
    advancedSteps: [
      "In advanced setup, also choose each competitor's target face, face size and distance.",
    ],
    teamAdvancedSteps: [
      "In advanced setup, also choose each member's target face, face size and distance.",
    ],
    fields: [
      { name: "Name", text: "How the competitor appears on the scoring page and in the results." },
      {
        name: "Bowstyle",
        text: "Recurve, compound, barebow and so on. Start typing to find it. Compound archers score only the inner ring as 10 where the round has a compound version.",
      },
      {
        name: "Handicap",
        text: "A number from 0 (the strongest) to 150; a lower number means a better archer. It may have decimals. It stays the same throughout the match.",
      },
    ],
    advancedFields: [
      { name: "Face type", text: "The kind of target face this competitor shoots at." },
      { name: "Face size", text: "The diameter of that face, in centimetres." },
      { name: "Distance", text: "How far this competitor shoots from the target." },
    ],
  },

  stage3: {
    intro:
      "Stage 3 of 3: check who shoots against whom in each pass. The pairings are drawn at random.",
    steps: [
      "Read the table: each row is a pass, listing its matches and anyone with no opponent (a bye, or sitting out).",
      "If you do not like the draw, choose Redraw pairings as often as you like.",
      "When you are happy, choose Confirm pairings and start event. After that the pairings cannot be changed.",
    ],
  },

  pass: {
    intro: "The event is shot one pass at a time. This page lists every match in the current pass.",
    steps: [
      "Choose Enter scores on a match, shoot it, and enter each competitor's score for the pass on that page.",
      "The table fills in the scores, each competitor's percentile (how good the score was for that competitor's own handicap) and the winner, who is the higher percentile.",
      "When every match is scored, choose Advance to next pass. Scores of the earlier pass can then no longer be changed.",
      "After the last pass the event is complete: view the results or download them.",
    ],
  },

  match: {
    intro:
      "Enter the scores of this match for the current pass. A competitor with a bye has no opponent, so only their own score is entered and nobody wins.",
    steps: [
      "Enter each competitor's total score for the pass (the total of all their arrows in it) and choose Save scores.",
      "The winner is the competitor whose score is at the higher percentile of their own distribution, not necessarily the higher raw score. If the percentiles are equal the higher score wins.",
      "If the percentile and the score are both equal, a closest-to-the-middle choice appears: pick the competitor whose arrow was closest to the middle of the target.",
      "To change scores later, return to this page and save again, until the event advances to the next pass.",
      "Turn on Graph view in the header to see the two score distributions and where each score fell.",
    ],
    teamSteps: [
      "For teams, enter each team's total: the sum of every member's arrows in the pass.",
    ],
  },

  singleMatch: {
    intro:
      "Score the match one set or end at a time. The page shows the entry box, the table of results so far and, if Graph view is on, the distributions.",
    steps: [
      "Enter each competitor's score for the set (or end) just shot, then choose Save. In a set system each set goes to the higher percentile (2 set points, or 1 each if drawn); in a cumulative system the running totals add up and the winner is decided after the last end.",
      "Only the latest set or end can be corrected: choose Edit on its row, change the scores and save.",
      "If the set system is level at one set point short of the target (for example 5-5 with 6 to win), or a cumulative match is level on percentile and total, a shoot-off decides it: each competitor shoots one arrow (a team, one arrow per member) and the total is entered as a shoot-off score.",
      "If a shoot-off is level on percentile and score, tick which competitor's arrow was closest to the middle.",
      "When the match is decided, the result is shown. You can then start a rematch with the same handicaps, or, for individuals, with handicaps updated from this match.",
    ],
    teamSteps: [
      "For teams, enter each team's total for the set or end: the sum of every member's arrows.",
    ],
  },

  series: {
    intro: "The results of every match in this event, latest first, and the series tally.",
    steps: [
      "Read each match card for its result and how it was decided.",
      "Use Download to save the results as a CSV or PDF file.",
      "To shoot another match, go back to the match page and choose a rematch once the current match is decided.",
    ],
  },

  calculator: {
    intro:
      "Works out a handicap from a score on a full round. Use it to find a starting handicap for Stage 2. The result is not stored anywhere.",
    steps: [
      "Choose Indoor or Outdoor, then the round the score was shot on.",
      "For an indoor round, tick the compound box if the score was shot with a compound bow.",
      "Enter the score for the whole round and choose Calculate. The handicap appears below; type it into the handicap box of the archer.",
    ],
  },

  maths: {
    intro:
      "Try the idea yourself: two archers with different handicaps, and how likely each score is for each of them.",
    steps: [
      "Choose a round and enter a handicap for archer A and for archer B.",
      "Optionally enter a score for each archer to see which of them would win that pass.",
      "Change the number of arrows in the pass to see how the spread of scores changes.",
    ],
  },
};

/** Shown in the New event dialog while Help is on. */
export const NEW_EVENT_HELP =
  "Choose the kind of event. It cannot be changed afterwards. Both kinds can be played by individuals or by teams.";

/** The inputs that have a description of their own. */
export type FieldKey =
  | "competitors"
  | "n_archers"
  | "n_teams"
  | "team_size"
  | "total_arrows"
  | "arrows_per_pass"
  | "setup_mode"
  | "round"
  | "match_system"
  | "arrows_per_set"
  | "arrows_per_end"
  | "n_ends"
  | "set_points"
  | "lookback"
  | "start_weight"
  | "pass_score"
  | "end_score"
  | "shoot_off_score"
  | "calc_kind"
  | "calc_round"
  | "calc_score"
  | "demo_round"
  | "demo_handicap"
  | "demo_score"
  | "demo_arrows";

export const FIELD_HELP: Record<FieldKey, string> = {
  competitors: "Individuals: each archer competes alone. Teams: groups of 2 to 6 archers compete.",
  n_archers: "How many archers take part, at least 2.",
  n_teams: "How many teams take part, at least 2.",
  team_size: "How many archers are in each team, from 2 to 6.",
  total_arrows: "How many arrows each competitor shoots in the whole event.",
  arrows_per_pass:
    "How many arrows each competitor shoots in one pass. Fewer arrows per pass means more passes and more matches.",
  setup_mode:
    "Simple: everyone shoots one standard round. Advanced: each archer has their own target.",
  round:
    "The standard round that sets the distance, target face and scoring. Start typing to search.",
  match_system: "How the match is decided: by sets or by the total over a fixed number of ends.",
  arrows_per_set: "How many arrows each competitor shoots in one set.",
  arrows_per_end: "How many arrows each competitor shoots in one end.",
  n_ends: "How many ends are shot before the match is decided on the totals.",
  set_points: "The match is won by the first competitor to reach this many set points.",
  lookback: "A whole number, 1 or more. A larger number averages over more of the recent passes.",
  start_weight:
    "A whole number, 1 or more. A larger number makes the handicap you entered count for longer.",
  pass_score:
    "The total of all this competitor's arrows in this pass: a whole number from 0 to the maximum shown.",
  end_score:
    "The total of this competitor's arrows in this set or end: a whole number from 0 to the maximum shown.",
  shoot_off_score:
    "The score of the shoot-off arrow (one per member for a team): a whole number from 0 to the maximum shown.",
  calc_kind: "Indoor or outdoor, which decides the list of rounds below.",
  calc_round: "The round the score was shot on. Start typing to search.",
  calc_score: "The total score for the whole round, as a whole number.",
  demo_round: "The round whose distance, target face and scoring are used.",
  demo_handicap: "A number from 0 (the strongest) to 150; lower is a better archer.",
  demo_score: "Leave empty to just see the curves, or enter a score to see its percentile.",
  demo_arrows: "How many arrows make up the pass, from 1 up to the round's number of arrows.",
};
