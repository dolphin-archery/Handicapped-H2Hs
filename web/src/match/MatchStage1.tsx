import {
  Alert,
  Button,
  Group,
  Loader,
  NumberInput,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Text,
} from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { useCurrentEvent } from "../app/currentEvent";
import { setupLocked, setupPath } from "../app/guards";
import { useServices } from "../app/services";
import { useFormDraft, type FormDraft } from "../app/useFormDraft";
import { EngineError } from "../engine/client";
import type {
  CompetitorKind,
  MatchSetupForm,
  MatchSystem,
  Options,
  SetupMode,
  SingleMatchDocument,
} from "../engine/types";
import { useBridgeQuery } from "../engine/useBridgeQuery";
import { useEngineStatus } from "../engine/useEngineStatus";
import { FieldNote, HelpPanel } from "../help/HelpPanel";
import { useFieldHelp, useHelpInputProps } from "../help/useHelp";
import { SetupShell } from "../setup/SetupShell";

/** Stage 1's values as typed (also its draft). */
export interface MatchStage1Values {
  /** Feedback 11: individuals or teams. */
  competitors: CompetitorKind;
  /** Members per team (teams only). */
  team_size: string | number;
  /** Null until the user chooses (there is no default system). */
  system: MatchSystem | null;
  arrows_per_end: string | number;
  set_points_to_win: string | number;
  n_ends: string | number;
  setup_mode: SetupMode;
  round: string;
}

const SYSTEM_DESCRIPTIONS: Record<MatchSystem, string> = {
  sets:
    "Each set is compared on its own: the higher percentile wins the set and 2 set points (a " +
    "full tie is a draw, 1 each). The first to the set points wins the match; a tie goes to a " +
    "shoot-off.",
  cumulative:
    "Every arrow of the match counts together. After the last end the higher percentile of the " +
    "total wins; a full tie goes to a shoot-off.",
};

/**
 * The match length defaults for a kind of competitor (AISpec 5.10, 5.11).
 *
 * @param options - The bridge's option lists.
 * @param competitors - Individuals or teams.
 * @returns Arrows per set or end, set points to win and number of ends.
 */
function matchDefaults(options: Options, competitors: CompetitorKind) {
  return competitors === "team" ? options.match.team_defaults : options.match.defaults;
}

/**
 * Stage 1's values as stored in the document, or the defaults for a match not yet set up.
 *
 * @param doc - The single match document.
 * @param options - The bridge's option lists (the defaults).
 * @returns The values.
 */
function fromDocument(doc: SingleMatchDocument, options: Options): MatchStage1Values {
  const { match, setup_mode, target } = doc.setup;
  const competitors = doc.setup.competitors ?? "individual";
  const defaults = matchDefaults(options, competitors);
  return {
    competitors,
    team_size: doc.setup.team_size ?? options.teams.default_size,
    system: match?.system ?? null,
    arrows_per_end: match?.arrows_per_end ?? defaults.arrows_per_end,
    set_points_to_win: match?.set_points_to_win ?? defaults.set_points_to_win,
    n_ends: match?.n_ends ?? defaults.n_ends,
    setup_mode,
    round: "round" in target ? target.round : options.defaults.round,
  };
}

/**
 * The `apply_match_setup` form for the values.
 *
 * @param values - The typed values.
 * @returns The bridge form.
 */
function toForm(values: MatchStage1Values): MatchSetupForm {
  return {
    competitors: values.competitors,
    ...(values.competitors === "team" ? { team_size: values.team_size } : {}),
    system: values.system,
    arrows_per_end: values.arrows_per_end,
    set_points_to_win: values.set_points_to_win,
    n_ends: values.n_ends,
    setup_mode: values.setup_mode,
    ...(values.setup_mode === "simple" ? { round: values.round } : {}),
  };
}

/**
 * Whether submitting would store what is already stored, so Continue can move on without
 * `apply_match_setup` (which clears the competitors).
 *
 * @param doc - The single match document.
 * @param values - The typed values.
 * @returns True if Stage 1 is done and nothing it stores would change.
 */
function unchanged(doc: SingleMatchDocument, values: MatchStage1Values): boolean {
  const { setup } = doc;
  const stored = setup.match;
  if (setup.stage < 1 || stored === null || stored.system !== values.system) return false;
  if ((setup.competitors ?? "individual") !== values.competitors) return false;
  if (values.competitors === "team" && String(setup.team_size) !== String(values.team_size)) {
    return false;
  }
  const length =
    values.system === "sets"
      ? String(values.set_points_to_win) === String(stored.set_points_to_win)
      : String(values.n_ends) === String(stored.n_ends);
  const sameTarget =
    values.setup_mode === "advanced" ||
    ("round" in setup.target && values.round === setup.target.round);
  return (
    length &&
    String(values.arrows_per_end) === String(stored.arrows_per_end) &&
    values.setup_mode === setup.setup_mode &&
    sameTarget
  );
}

/**
 * `#/e/:id/setup/1` of a single match (UISpec.md 7.3, Single match setup): the scoring system, the
 * match length and the target. Values are kept as a draft while typing; Continue calls
 * `apply_match_setup`, stores the document, then opens Stage 2. Read-only once the match started.
 *
 * @param props.doc - The single match document.
 * @returns The view.
 */
export function MatchStage1({ doc }: { doc: SingleMatchDocument }) {
  const draft = useFormDraft<MatchStage1Values>(doc.id, "stage1");
  const options = useBridgeQuery("options", {});
  let body;
  if (options.state === "error") {
    body = (
      <Alert color="red" title="Stage 1 cannot load">
        {options.error.message}
      </Alert>
    );
  } else if (!draft.loaded || options.state !== "ok") {
    body = <Loader role="status" aria-label="Loading the form" />;
  } else {
    const stored = fromDocument(doc, options.data);
    body = (
      <MatchStage1Fields
        doc={doc}
        draft={draft}
        options={options.data}
        initial={setupLocked(doc) ? stored : { ...stored, ...draft.draft }}
      />
    );
  }
  return (
    <SetupShell doc={doc} stage={1}>
      {body}
    </SetupShell>
  );
}

/**
 * Stage 1's fields once the draft and the option lists have loaded.
 *
 * @param props.doc - The single match document.
 * @param props.draft - The form's draft.
 * @param props.options - The bridge's option lists.
 * @param props.initial - The values to start from (the draft, else the document's).
 * @returns The form.
 */
function MatchStage1Fields({
  doc,
  draft,
  options,
  initial,
}: {
  doc: SingleMatchDocument;
  draft: FormDraft<MatchStage1Values>;
  options: Options;
  initial: MatchStage1Values;
}) {
  const { engine } = useServices();
  const { commit } = useCurrentEvent();
  const navigate = useNavigate();
  const engineStatus = useEngineStatus(engine);
  const [values, setValues] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const locked = setupLocked(doc);
  const { min_length: min, max_length: max } = options.match;
  const team = values.competitors === "team";
  const fh = useFieldHelp();
  const hw = useHelpInputProps();

  function change(next: Partial<MatchStage1Values>) {
    const merged = { ...values, ...next };
    setValues(merged);
    draft.save(merged);
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (unchanged(doc, values)) {
      await draft.discard();
      navigate(setupPath(doc.id, 2));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const answer = await engine.call("apply_match_setup", { doc, form: toForm(values) });
      if (!answer.ok) {
        setError(answer.error.message);
        return;
      }
      if (!(await commit(answer.data.document))) return;
      await draft.discard();
      navigate(setupPath(doc.id, 2));
    } catch (caught) {
      setError(caught instanceof EngineError ? caught.message : String(caught));
    } finally {
      setBusy(false);
    }
  }

  /** Switch individuals or teams: a length still at the old default takes the new one. */
  function changeCompetitors(competitors: CompetitorKind) {
    const before = matchDefaults(options, values.competitors);
    const after = matchDefaults(options, competitors);
    const same = (value: string | number, old: number) => String(value) === String(old);
    change({
      competitors,
      arrows_per_end: same(values.arrows_per_end, before.arrows_per_end)
        ? after.arrows_per_end
        : values.arrows_per_end,
      set_points_to_win: same(values.set_points_to_win, before.set_points_to_win)
        ? after.set_points_to_win
        : values.set_points_to_win,
      n_ends: same(values.n_ends, before.n_ends) ? after.n_ends : values.n_ends,
    });
  }

  const lengthProps = {
    inputMode: "numeric" as const,
    allowDecimal: false,
    min,
    max,
    clampBehavior: "none" as const,
    readOnly: locked,
  };

  return (
    <form onSubmit={(event) => void onSubmit(event)}>
      <Stack>
        <HelpPanel page="matchStage1" team={team} />
        <Text size="sm" c="dimmed">
          Set up the match. The two {team ? "teams" : "competitors"}&apos; names, bowstyles and
          handicaps are entered next, in Stage 2.
        </Text>
        <div aria-live="polite">
          {error !== null && (
            <Alert color="red" title="Please check the setup" data-testid="stage1-error">
              {error}
            </Alert>
          )}
        </div>

        <div>
          <Text size="sm" fw={500} id="competitors-label" mb={4}>
            Competitors
          </Text>
          <FieldNote field="competitors" />
          <SegmentedControl
            aria-labelledby="competitors-label"
            data={[
              { value: "individual", label: "Individuals" },
              { value: "team", label: "Teams" },
            ]}
            value={values.competitors}
            onChange={(value) => changeCompetitors(value as CompetitorKind)}
            readOnly={locked}
            data-testid="competitors"
          />
        </div>
        {team && (
          <NumberInput
            label="Team size (2 to 6)"
            description={fh("team_size")}
            inputMode="numeric"
            allowDecimal={false}
            min={options.teams.min_size}
            max={options.teams.max_size}
            clampBehavior="none"
            value={values.team_size}
            onChange={(value) => change({ team_size: value })}
            readOnly={locked}
            maw={240}
          />
        )}

        <div>
          <Text size="sm" fw={500} id="system-label" mb={4}>
            Scoring system
          </Text>
          <FieldNote field="match_system" />
          <SegmentedControl
            aria-labelledby="system-label"
            aria-describedby="system-description"
            data={[
              { value: "sets", label: "Set system" },
              { value: "cumulative", label: "Cumulative system" },
            ]}
            value={values.system ?? ""}
            onChange={(value) => change({ system: value as MatchSystem })}
            readOnly={locked}
            data-testid="match-system"
          />
          <Text size="xs" c="dimmed" mt="xs" id="system-description">
            {values.system === null
              ? "Choose how the match is decided."
              : SYSTEM_DESCRIPTIONS[values.system]}
          </Text>
        </div>

        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <NumberInput
            label={
              (values.system === "cumulative" ? "Arrows per end" : "Arrows per set") +
              (team ? " (per archer)" : "")
            }
            description={fh(values.system === "cumulative" ? "arrows_per_end" : "arrows_per_set")}
            {...hw}
            value={values.arrows_per_end}
            onChange={(value) => change({ arrows_per_end: value })}
            {...lengthProps}
          />
          {values.system === "cumulative" ? (
            <NumberInput
              label="Number of ends"
              description={fh("n_ends")}
              {...hw}
              value={values.n_ends}
              onChange={(value) => change({ n_ends: value })}
              {...lengthProps}
            />
          ) : (
            <NumberInput
              label="Set points to win"
              description={fh("set_points", "A set win is worth 2 set points and a draw 1 each.")}
              {...hw}
              value={values.set_points_to_win}
              onChange={(value) => change({ set_points_to_win: value })}
              {...lengthProps}
            />
          )}
        </SimpleGrid>

        <div>
          <Text size="sm" fw={500} id="setup-mode-label" mb={4}>
            Setup mode
          </Text>
          <FieldNote field="setup_mode" />
          <SegmentedControl
            aria-labelledby="setup-mode-label"
            data={[
              { value: "simple", label: "Simple" },
              { value: "advanced", label: "Advanced" },
            ]}
            value={values.setup_mode}
            onChange={(value) => change({ setup_mode: value as SetupMode })}
            readOnly={locked}
          />
        </div>

        {values.setup_mode === "simple" ? (
          <>
            <Text size="xs" c="dimmed">
              Simple setup: both competitors shoot the same standard round, with its distance,
              target face, scoring and indoor or outdoor arrow size as the round defines them.
              Compound archers shoot the round&apos;s compound version (inner 10 only) where it has
              one. Only the round&apos;s distance, face and scoring are used: the length of the
              match is set above.
            </Text>
            <Select
              label="Round"
              description={fh("round")}
              searchable
              allowDeselect={false}
              maxDropdownHeight={320}
              data={options.rounds}
              value={values.round === "" ? null : values.round}
              placeholder="Choose a round"
              nothingFoundMessage="No round matches"
              onChange={(value) => value !== null && change({ round: value })}
              readOnly={locked}
              data-testid="round-select"
            />
          </>
        ) : (
          <Text size="sm" data-testid="advanced-note">
            Advanced setup: each competitor shoots their own target face type, face size and
            distance. You choose them for each competitor in Stage 2.
          </Text>
        )}

        {!locked && (
          <Group>
            <Button
              type="submit"
              loading={busy || engineStatus.state === "loading"}
              disabled={engineStatus.state === "failed"}
            >
              Continue
            </Button>
          </Group>
        )}
      </Stack>
    </form>
  );
}
