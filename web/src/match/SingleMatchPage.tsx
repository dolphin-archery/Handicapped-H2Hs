import {
  Alert,
  Anchor,
  Button,
  Grid,
  Group,
  Loader,
  NumberInput,
  Paper,
  Radio,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { useCurrentEvent } from "../app/currentEvent";
import { useServices } from "../app/services";
import { useSettings } from "../app/settings";
import { useFormDraft, type FormDraft } from "../app/useFormDraft";
import { MatchChartPanel } from "../chart/MatchChartPanel";
import { usePageTitle } from "../components/usePageTitle";
import { EngineError } from "../engine/client";
import type {
  Envelope,
  SingleMatchData,
  SingleMatchDocument,
  SingleMatchResult,
} from "../engine/types";
import { useBridgeQuery } from "../engine/useBridgeQuery";
import { MatchTable } from "./MatchTable";
import { HelpPanel } from "../help/HelpPanel";
import { useFieldHelp, useHelpInputProps } from "../help/useHelp";
import { RematchPanel } from "./RematchPanel";

/** The score form's values as typed (also its draft). */
export interface EntryDraft {
  /** Which entry the values are for: "end:3" (a set or end) or "shoot-off". */
  form: string;
  /** Competitor position (as text) -> the score box's value. */
  scores: Record<string, string | number>;
  /** The position chosen as closest to the middle, or null. */
  closest: number | null;
  /** Whether the closest-to-the-middle choice is on screen (a refused tie, or a saved choice). */
  tiebreak: boolean;
}

/** Which entry the score form is for now. */
type Entry =
  | { kind: "end"; index: number; label: string; editing: boolean }
  | { kind: "shoot_off"; editing: boolean };

/**
 * The entry the form is for: the one being corrected, else the shoot-off when due, else the next
 * set or end; null once the match is decided and nothing is being corrected.
 *
 * @param data - The bridge's single match data.
 * @param correcting - The entry the user chose to correct, if any.
 * @returns The entry, or null.
 */
function currentEntry(
  data: SingleMatchData,
  correcting: { end: number } | "shoot_off" | null,
): Entry | null {
  const { match } = data;
  if (correcting === "shoot_off") return { kind: "shoot_off", editing: true };
  if (correcting !== null) {
    return {
      kind: "end",
      index: correcting.end,
      label: `${match.end_name} ${correcting.end + 1}`,
      editing: true,
    };
  }
  if (match.shoot_off_due && match.shoot_off === null) return { kind: "shoot_off", editing: false };
  if (match.next_entry !== null) {
    return { kind: "end", ...match.next_entry, editing: false };
  }
  return null;
}

/**
 * The form key of an entry, to tell a draft for one entry from another's.
 *
 * @param match - The match number (rematches are separate entries).
 * @param entry - The entry.
 * @returns e.g. "2:end:3".
 */
function entryKey(match: number, entry: Entry): string {
  return `${match}:${entry.kind === "end" ? `end:${entry.index}` : "shoot-off"}`;
}

/**
 * `#/e/:id/match`: score the current match of a single match event (UISpec.md 7.3, Single match
 * scoring), from the bridge's `single_match`. Saving calls `record_end` or `record_shoot_off`,
 * stores the document, then shows the new state.
 *
 * @param props.doc - The single match document.
 * @returns The view.
 */
export function SingleMatchPage({ doc }: { doc: SingleMatchDocument }) {
  const view = useBridgeQuery("single_match", { doc }, true);
  const draft = useFormDraft<EntryDraft>(doc.id, "scoring");
  usePageTitle("Match");
  if (view.state === "error") {
    return (
      <Alert color="red" title="This match cannot be opened">
        {view.error.message}
      </Alert>
    );
  }
  if (view.state === "loading" || !draft.loaded) {
    return <Loader role="status" aria-label="Loading the match" />;
  }
  return <MatchBody doc={doc} stored={view.data} draft={draft} />;
}

/**
 * The match page once loaded.
 *
 * @param props.doc - The single match document.
 * @param props.stored - The bridge's data for the stored document.
 * @param props.draft - The score form's draft.
 * @returns The body.
 */
function MatchBody({
  doc,
  stored,
  draft,
}: {
  doc: SingleMatchDocument;
  stored: SingleMatchData;
  draft: FormDraft<EntryDraft>;
}) {
  const { engine } = useServices();
  const { commit } = useCurrentEvent();
  const { settings } = useSettings();
  const [data, setData] = useState(stored);
  const [correcting, setCorrecting] = useState<{ end: number } | "shoot_off" | null>(null);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [values, setValues] = useState<EntryDraft | null>(draft.draft ?? null);
  const { match, tally } = data;
  const [a, b] = match.competitors;
  const team = data.competitors === "team";
  const fh = useFieldHelp();
  const hw = useHelpInputProps();
  const entry = currentEntry(data, correcting);
  const key = entry === null ? null : entryKey(match.match_number, entry);
  const id = encodeURIComponent(doc.id);

  /** The form's values: the draft if it is for this entry, else the entry's stored scores. */
  function startValues(): EntryDraft {
    if (entry === null || key === null)
      return { form: "", scores: {}, closest: null, tiebreak: false };
    if (values !== null && values.form === key) return values;
    const stored: Record<string, string | number> = {};
    if (entry.editing && entry.kind === "end") {
      const row = match.rows[entry.index];
      match.competitors.forEach((c, i) => (stored[String(c.position)] = row.scores[i]));
    } else if (entry.editing && match.shoot_off !== null) {
      match.competitors.forEach(
        (c, i) => (stored[String(c.position)] = match.shoot_off!.scores[i]),
      );
    }
    const closest =
      entry.editing && match.shoot_off?.decided_by === "closest" ? match.shoot_off.closest : null;
    return { form: key, scores: stored, closest, tiebreak: closest !== null };
  }
  const current = startValues();

  function change(next: Partial<EntryDraft>) {
    const merged = { ...current, ...next };
    setValues(merged);
    draft.save(merged);
  }

  /**
   * Run a match-changing command, store the new document, then show the new state.
   *
   * @param call - Sends the command.
   * @param onTie - Called when the bridge asks for the closest-to-the-middle choice.
   */
  async function run(call: () => Promise<Envelope<SingleMatchResult>>, onTie?: () => void) {
    setBusy(true);
    setError(null);
    try {
      const answer = await call();
      if (!answer.ok) {
        setError(answer.error);
        if (answer.error.code === "tiebreak_required") onTie?.();
        return;
      }
      if (!(await commit(answer.data.document))) return;
      await draft.discard();
      setValues(null);
      setCorrecting(null);
      setData(answer.data);
    } catch (caught) {
      setError({
        code: "internal",
        message: caught instanceof EngineError ? caught.message : String(caught),
      });
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    if (entry === null) return;
    if (entry.kind === "end") {
      void run(() =>
        engine.call("record_end", { doc, index: entry.index, scores: current.scores }),
      );
    } else {
      void run(
        () =>
          engine.call("record_shoot_off", {
            doc,
            scores: current.scores,
            closest: current.tiebreak ? current.closest : null,
          }),
        () => change({ tiebreak: true }),
      );
    }
  }

  const noun = entry?.kind === "shoot_off" ? "shoot-off" : match.end_name.toLowerCase();
  const form = entry !== null && (
    <Paper withBorder radius="md" p="md" data-testid="entry-card">
      <form onSubmit={save}>
        <Stack>
          <Text fw={600} data-testid="entry-title">
            {entry.kind === "shoot_off"
              ? entry.editing
                ? "Correct the shoot-off"
                : "Shoot-off"
              : entry.editing
                ? `Correct ${entry.label}`
                : entry.label}
          </Text>
          {entry.kind === "shoot_off" && (
            <Alert color="yellow" data-testid="shoot-off-alert">
              {team
                ? "The match is level, so a shoot-off decides it: one arrow from each member of each team, entered as the team's total."
                : "The match is level, so a shoot-off decides it: one arrow each."}
            </Alert>
          )}
          {match.competitors.map((c, i) => (
            <NumberInput
              key={c.position}
              label={
                entry.kind === "shoot_off"
                  ? `${c.name} shoot-off score (0-${c.max_shoot_off_score})`
                  : `${c.name} score (0-${c.max_end_score})`
              }
              description={fh(
                entry.kind === "shoot_off" ? "shoot_off_score" : "end_score",
                c.members === undefined
                  ? undefined
                  : `Team total of ${c.members.map((m) => m.name).join(", ")}`,
              )}
              {...hw}
              inputMode="numeric"
              hideControls
              clampBehavior="none"
              data-autofocus={i === 0 || undefined}
              autoFocus={i === 0}
              readOnly={busy}
              value={current.scores[String(c.position)] ?? ""}
              onChange={(value) =>
                change({ scores: { ...current.scores, [String(c.position)]: value } })
              }
            />
          ))}
          {entry.kind === "shoot_off" && current.tiebreak && (
            <Radio.Group
              label="Tie-break: closest to the middle"
              description={`The percentile and the score are tied, so the shoot-off is decided by whose arrow was closest to the middle of the target. Choose that one ${team ? "team" : "competitor"}: they win.`}
              value={current.closest === null ? null : String(current.closest)}
              onChange={(value) => change({ closest: Number(value) })}
              data-testid="tiebreak"
            >
              <Group mt="xs">
                <Radio value={String(a.position)} label={a.name} />
                <Radio value={String(b.position)} label={b.name} />
              </Group>
            </Radio.Group>
          )}
          <div aria-live="polite">
            {error !== null && (
              <Alert
                color={error.code === "tiebreak_required" ? "yellow" : "red"}
                data-testid="match-error"
              >
                {error.message}
              </Alert>
            )}
          </div>
          <Group>
            <Button type="submit" loading={busy}>
              {entry.editing ? `Save changed ${noun}` : `Save ${noun}`}
            </Button>
            {entry.editing && (
              <Button
                variant="default"
                onClick={() => {
                  setCorrecting(null);
                  setError(null);
                  setValues(null);
                  void draft.discard();
                }}
              >
                Cancel
              </Button>
            )}
          </Group>
        </Stack>
      </form>
    </Paper>
  );

  const result = match.decided && match.result_line !== null && (
    <Alert color="teal" title="Match decided" data-testid="match-result">
      <Text size="sm">{match.result_line}</Text>
      {match.match_handicaps !== null && (
        <Text size="sm" mt={4} data-testid="match-handicaps">
          Match handicaps (from this match): {a.name} {match.match_handicaps[0]}, {b.name}{" "}
          {match.match_handicaps[1]}.
        </Text>
      )}
    </Alert>
  );

  return (
    <Stack>
      <HelpPanel page="singleMatch" team={team} />
      <div>
        <Title order={1}>
          {a.name} vs {b.name}
        </Title>
        <Text size="sm" c="dimmed" data-testid="match-subtitle">
          Match {match.match_number}
          {match.n_matches > 1 && ` of ${match.n_matches}`}
          {" · "}
          {match.settings.system === "sets"
            ? `set system, ${match.settings.set_points_to_win} set points to win`
            : `cumulative system, ${match.settings.n_ends} ends`}
          {` · ${match.settings.arrows_per_end} arrows per ${team ? "archer per " : ""}${match.end_name.toLowerCase()}`}
          {" · "}
          <Anchor component={Link} to={`/e/${id}/series`} size="sm">
            Series results
          </Anchor>
        </Text>
        {a.members !== undefined && b.members !== undefined && (
          <Text size="sm" data-testid="team-members">
            {[a, b]
              .map((c) => `${c.name}: ${(c.members ?? []).map((m) => m.name).join(", ")}`)
              .join(" · ")}
          </Text>
        )}
        {a.handicap !== undefined && b.handicap !== undefined && (
          <Text size="sm" data-testid="handicaps-used">
            Handicaps this match: {a.name} {a.handicap}, {b.name} {b.handicap}
          </Text>
        )}
        {match.n_matches > 1 && (
          <Text size="sm" fw={600} data-testid="series-tally">
            Series: {tally.text}
          </Text>
        )}
        {match.settings.system === "sets" && match.set_points !== null && (
          <Text size="sm" data-testid="set-points">
            Set points: {a.name} {match.set_points[0]} - {match.set_points[1]} {b.name}
          </Text>
        )}
      </div>
      <Grid gap="lg">
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Stack>
            {form}
            {result}
            <RematchPanel doc={doc} data={data} onChange={setData} />
            <MatchTable
              view={match}
              onEdit={
                match.is_current && match.correctable_index !== null
                  ? (index) => {
                      setCorrecting({ end: index });
                      setError(null);
                    }
                  : undefined
              }
              onEditShootOff={
                match.shoot_off_correctable
                  ? () => {
                      setCorrecting("shoot_off");
                      setError(null);
                    }
                  : undefined
              }
            />
          </Stack>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }} data-testid="chart-column">
          {settings.graph_view ? (
            <Paper withBorder radius="md" p="md">
              <MatchChartPanel doc={doc} matchIndex={match.match_index} />
            </Paper>
          ) : (
            <Text size="sm" c="dimmed" data-testid="graph-view-off">
              Graph view is off. Turn it on in the header to compare the two{" "}
              {team ? "teams" : "competitors"}&apos; score distributions.
            </Text>
          )}
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
