import {
  Alert,
  Anchor,
  Button,
  Card,
  Group,
  Loader,
  NumberInput,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  useMatches,
} from "@mantine/core";
import { useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { useCurrentEvent } from "../app/currentEvent";
import { setupLocked, setupPath } from "../app/guards";
import { useServices } from "../app/services";
import { fitTeams, teamRowsFromDocument } from "../app/teams";
import { useFormDraft, type FormDraft } from "../app/useFormDraft";
import { CalculatorDrawer } from "../components/CalculatorForm";
import { EngineError } from "../engine/client";
import type {
  Options,
  RoundRobinDocument,
  SingleMatchDocument,
  Stage2Field,
  Stage2Row,
  TeamRow,
} from "../engine/types";
import { useBridgeQuery } from "../engine/useBridgeQuery";
import { useEngineStatus } from "../engine/useEngineStatus";
import { bestBowstyle, startsWith } from "./bowstyle";
import { drawSeed } from "./drawSeed";
import { HelpPanel } from "../help/HelpPanel";
import { SetupShell } from "./SetupShell";

/** Stage 2's draft of a team event: the teams as typed. */
export interface TeamStage2Draft {
  teams: TeamRow[];
}

/** A rejected submit: the bridge message, and the team, member (null: the team's name) and field. */
interface TeamError {
  message: string;
  row: number | null;
  member: number | null;
  field: Stage2Field | null;
}

const FIELD_LABELS: Partial<Record<Stage2Field, string>> = {
  name: "Name",
  bowstyle: "Bowstyle",
  handicap: "Handicap",
  face_type: "Face type",
  face_cm: "Face size",
  distance: "Distance",
};

/** Minimum widths of the table's inputs, as the individual table has. */
const FIELD_WIDTHS: Partial<Record<Stage2Field, number>> = {
  name: 160,
  bowstyle: 130,
  handicap: 90,
  face_type: 240,
  face_cm: 100,
  distance: 110,
};

/** The offending row's highlight: the theme's light red, plus a red outline. */
const INVALID_STYLE = {
  backgroundColor: "var(--mantine-color-red-light)",
  outline: "2px solid var(--mantine-color-red-filled)",
  outlineOffset: -2,
};

/**
 * `#/e/:id/setup/2` of a team event, round robin or single match (UISpec.md 7.3, Teams): one
 * section per team with its name and a row per member. The bridge's `apply_stage2` checks the
 * rows and names the team, member and field of the first problem. Values are kept as a draft;
 * read-only once the event has started. Handicap updating does not exist for teams.
 *
 * @param props.doc - The team event document (round robin or single match).
 * @returns The view.
 */
export function TeamStage2({ doc }: { doc: RoundRobinDocument | SingleMatchDocument }) {
  const draft = useFormDraft<TeamStage2Draft>(doc.id, "stage2");
  const options = useBridgeQuery("options", {});
  const body: ReactNode =
    options.state === "error" ? (
      <Alert color="red" title="Stage 2 cannot load">
        {options.error.message}
      </Alert>
    ) : !draft.loaded || options.state !== "ok" ? (
      <Loader role="status" aria-label="Loading the form" />
    ) : (
      <TeamStage2Form doc={doc} draft={draft} options={options.data} />
    );
  return (
    <SetupShell doc={doc} stage={2} wide>
      {body}
    </SetupShell>
  );
}

/**
 * The form once the draft and the option lists have loaded.
 *
 * @param props.doc - The team event document.
 * @param props.draft - The form's draft.
 * @param props.options - The bridge's option lists.
 * @returns The form.
 */
function TeamStage2Form({
  doc,
  draft,
  options,
}: {
  doc: RoundRobinDocument | SingleMatchDocument;
  draft: FormDraft<TeamStage2Draft>;
  options: Options;
}) {
  const { engine } = useServices();
  const { commit } = useCurrentEvent();
  const navigate = useNavigate();
  const engineStatus = useEngineStatus(engine);
  const single = doc.format === "single_match";
  const locked = setupLocked(doc);
  const count = doc.format === "single_match" ? 2 : doc.setup.n_archers;
  const size = doc.setup.team_size ?? 2;
  const stored = teamRowsFromDocument(doc.teams);
  const [teams, setTeams] = useState(() =>
    fitTeams(locked ? stored : (draft.draft?.teams ?? stored), count, size),
  );
  const [error, setError] = useState<TeamError | null>(null);
  const [busy, setBusy] = useState(false);
  const [calculatorOpen, setCalculatorOpen] = useState(false);
  const nameRefs = useRef<(HTMLInputElement | null)[]>([]);
  const cards = useMatches({ base: true, sm: false });
  const advanced = doc.setup.setup_mode === "advanced";
  const { defaults } = options;
  const info = useBridgeQuery("stage2_info", single ? null : { doc });
  const roundName =
    "round" in doc.setup.target
      ? options.rounds
          .flatMap((group) => group.items)
          .find((item) => item.value === (doc.setup.target as { round: string }).round)?.label
      : undefined;

  function store(next: TeamRow[]) {
    setTeams(next);
    draft.save({ teams: next });
  }

  function changeName(t: number, name: string) {
    store(teams.map((team, i) => (i === t ? { ...team, name } : team)));
  }

  function changeMember(t: number, m: number, changes: Partial<Stage2Row>) {
    store(
      teams.map((team, i) =>
        i === t
          ? {
              ...team,
              members: team.members.map((row, j) => (j === m ? { ...row, ...changes } : row)),
            }
          : team,
      ),
    );
  }

  // Advanced fields left untouched take the individual form's defaults.
  const faceType = (row: Stage2Row) => row.face_type ?? defaults.face_type;
  const faceCm = (row: Stage2Row) => String(row.face_cm ?? defaults.face_cm);
  const distance = (row: Stage2Row) => row.distance ?? defaults.distance_key;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const rows = teams.map((team) => ({
      name: team.name,
      members: team.members.map((row) => ({
        name: row.name,
        bowstyle: row.bowstyle,
        handicap: row.handicap,
        ...(advanced
          ? { distance: distance(row), face_cm: faceCm(row), face_type: faceType(row) }
          : {}),
      })),
    }));
    try {
      const answer = await engine.call("apply_stage2", {
        doc,
        archers: rows,
        updating: { update_handicaps: false },
        seed: single ? 0 : drawSeed(),
      });
      if (!answer.ok) {
        setError({
          message: answer.error.message,
          row: answer.error.row ?? null,
          member: answer.error.member ?? null,
          field: answer.error.field ?? null,
        });
        return;
      }
      if (!(await commit(answer.data.document))) return;
      await draft.discard();
      navigate(single ? `/e/${encodeURIComponent(doc.id)}/match` : setupPath(doc.id, 3));
    } catch (caught) {
      const message = caught instanceof EngineError ? caught.message : String(caught);
      setError({ message, row: null, member: null, field: null });
    } finally {
      setBusy(false);
    }
  }

  /** A member's field is the one the error names; the team's name is the member-less error. */
  const invalid = (t: number, m: number | null, field: Stage2Field) =>
    error !== null && error.row === t && error.member === m && error.field === field;
  const memberInvalid = (t: number, m: number) =>
    error !== null && error.row === t && error.member === m;
  const teamInvalid = (t: number) => error !== null && error.row === t && error.member === null;

  /** Enter in a name moves to the next name box (the team's name, then its members'). */
  function nameKeyDown(slot: number, event: KeyboardEvent<HTMLInputElement>) {
    const next = nameRefs.current[slot + 1];
    if (event.key === "Enter" && next) {
      event.preventDefault();
      next.focus();
    }
  }

  const slotOf = (t: number, m: number) => t * (size + 1) + m + 1;

  /**
   * One member's input for a field, labelled visibly in a card and by `aria-label` in the table
   * (whose header names the column); the accessible name says whose it is.
   *
   * @param field - The field.
   * @param t - The team (0-based).
   * @param m - The member (0-based).
   * @returns The input.
   */
  function memberField(field: Stage2Field, t: number, m: number): ReactNode {
    const row = teams[t].members[m];
    const label = FIELD_LABELS[field];
    const name = `${label}, team ${t + 1} member ${m + 1}`;
    const labelProps = cards
      ? { label, "aria-label": name }
      : { "aria-label": name, miw: FIELD_WIDTHS[field] };
    const common = { ...labelProps, error: invalid(t, m, field), readOnly: locked };
    switch (field) {
      case "name":
        return (
          <TextInput
            {...common}
            ref={(el) => {
              nameRefs.current[slotOf(t, m)] = el;
            }}
            value={String(row.name)}
            onChange={(e) => changeMember(t, m, { name: e.currentTarget.value })}
            onKeyDown={(e) => nameKeyDown(slotOf(t, m), e)}
            autoComplete="off"
          />
        );
      case "bowstyle":
        return (
          <Select
            {...common}
            placeholder="Choose or type..."
            data={options.bowstyles}
            searchable
            filter={startsWith}
            selectFirstOptionOnChange
            value={row.bowstyle || null}
            onChange={(value) => changeMember(t, m, { bowstyle: value ?? "" })}
            onBlur={(e) => {
              // The box still holds what was typed: leaving it chooses the best match.
              const match = bestBowstyle(e.currentTarget.value, options.bowstyles);
              if (!locked && match !== null && match !== row.bowstyle) {
                changeMember(t, m, { bowstyle: match });
              }
            }}
          />
        );
      case "handicap":
        return (
          <NumberInput
            {...common}
            inputMode="decimal"
            step={0.1}
            min={options.min_handicap}
            max={options.max_handicap}
            clampBehavior="none"
            hideControls
            value={row.handicap}
            onChange={(value) => changeMember(t, m, { handicap: value })}
          />
        );
      case "face_type":
        return (
          <Select
            {...common}
            data={options.face_types}
            value={faceType(row) || null}
            onChange={(value) => changeMember(t, m, { face_type: value ?? "" })}
          />
        );
      case "face_cm":
        return (
          <Select
            {...common}
            data={options.advanced_face_sizes.map((s) => ({
              value: String(s),
              label: `${s} cm`,
            }))}
            value={faceCm(row) || null}
            onChange={(value) => changeMember(t, m, { face_cm: value ?? "" })}
          />
        );
      default:
        return (
          <Select
            {...common}
            searchable
            data={options.distance_groups}
            value={distance(row) || null}
            onChange={(value) => changeMember(t, m, { distance: value ?? "" })}
          />
        );
    }
  }

  const fields: Stage2Field[] = advanced
    ? ["name", "bowstyle", "handicap", "face_type", "face_cm", "distance"]
    : ["name", "bowstyle", "handicap"];

  /** The team's name input, above its members. */
  function teamName(t: number): ReactNode {
    return (
      <TextInput
        label="Team name"
        aria-label={`Team name, team ${t + 1}`}
        maw={360}
        mb="xs"
        ref={(el) => {
          nameRefs.current[t * (size + 1)] = el;
        }}
        value={String(teams[t].name)}
        onChange={(e) => changeName(t, e.currentTarget.value)}
        onKeyDown={(e) => nameKeyDown(t * (size + 1), e)}
        error={invalid(t, null, "name")}
        readOnly={locked}
        autoComplete="off"
      />
    );
  }

  const cardStyle = (t: number) => (teamInvalid(t) ? INVALID_STYLE : undefined);
  const heading = (t: number) => (
    <Text fw={600} size="sm" mb="xs">
      Team {t + 1}
    </Text>
  );

  let intro: ReactNode;
  if (advanced) {
    intro = (
      <>
        Enter each of the {count} teams, with a name and {size} members, and the target face type,
        face size and distance each member shoots. A distance of up to 25 m / 25 yd counts as indoor
        and anything further as outdoor. The face type is used exactly as chosen, so a Compound
        archer who should score only the inner ring as 10 needs a compound face type.
      </>
    );
  } else if (single) {
    intro = (
      <>
        Enter the two teams, each with a name and {size} members. Everyone shoots{" "}
        {roundName ?? "the chosen"} round; Compound archers shoot its compound version, where only
        the inner ring scores 10, if it has one.
      </>
    );
  } else if (info.state === "ok" && info.data.target.round_name !== null) {
    const target = info.data.target;
    intro = (
      <>
        Enter each of the {count} teams, with a name and {size} members. Everyone shoots the{" "}
        {target.round_name} round ({target.distance_label}, {target.face_cm} cm face,{" "}
        {target.indoor ? "indoor" : "outdoor"})
        {target.compound_round_name !== null &&
          `; Compound archers shoot ${target.compound_round_name}, where only the inner ring scores 10`}
        .
      </>
    );
  } else {
    intro = (
      <>
        Enter each of the {count} teams, with a name and {size} members. Everyone shoots the same
        round.
      </>
    );
  }

  // The drawer stays outside the form: React events bubble through portals, so the calculator's
  // own submit would otherwise also submit this form.
  return (
    <>
      <form onSubmit={(event) => void submit(event)}>
        <Stack>
          <HelpPanel page={single ? "matchStage2" : "stage2"} team advanced={advanced} />
          <Text size="sm">{intro}</Text>
          {!locked && (
            <Group>
              <Button variant="default" onClick={() => setCalculatorOpen(true)}>
                Handicap calculator
              </Button>
              <Text size="xs" c="dimmed">
                Need to work out a starting handicap? The calculator opens beside this form.
              </Text>
            </Group>
          )}
          <div aria-live="polite">
            {error !== null && (
              <Alert color="red" title="Please check the teams" data-testid="stage2-error">
                {error.message}
              </Alert>
            )}
          </div>

          {cards ? (
            <Stack data-testid="team-cards">
              {teams.map((team, t) => (
                <Card
                  key={t}
                  withBorder
                  padding="sm"
                  data-testid={`team-card-${t}`}
                  data-invalid={teamInvalid(t) || undefined}
                  style={cardStyle(t)}
                >
                  {heading(t)}
                  {teamName(t)}
                  <Stack gap="sm">
                    {team.members.map((_, m) => (
                      <Card
                        key={m}
                        withBorder
                        padding="xs"
                        data-invalid={memberInvalid(t, m) || undefined}
                        style={memberInvalid(t, m) ? INVALID_STYLE : undefined}
                      >
                        <Text fw={500} size="xs" c="dimmed" mb="xs">
                          Member {m + 1}
                        </Text>
                        <Stack gap="xs">
                          {fields.map((f) => (
                            <div key={f}>{memberField(f, t, m)}</div>
                          ))}
                        </Stack>
                      </Card>
                    ))}
                  </Stack>
                </Card>
              ))}
            </Stack>
          ) : (
            <Stack data-testid="team-sections">
              {teams.map((team, t) => (
                <Card
                  key={t}
                  withBorder
                  padding="sm"
                  data-testid={`team-section-${t}`}
                  data-invalid={teamInvalid(t) || undefined}
                  style={cardStyle(t)}
                >
                  {heading(t)}
                  {teamName(t)}
                  <Table.ScrollContainer minWidth={advanced ? 1000 : 560}>
                    <Table verticalSpacing="xs">
                      <Table.Thead>
                        <Table.Tr>
                          <Table.Th w={40}>#</Table.Th>
                          {fields.map((f) => (
                            <Table.Th key={f}>{FIELD_LABELS[f]}</Table.Th>
                          ))}
                        </Table.Tr>
                      </Table.Thead>
                      <Table.Tbody>
                        {team.members.map((_, m) => (
                          <Table.Tr
                            key={m}
                            data-invalid={memberInvalid(t, m) || undefined}
                            style={memberInvalid(t, m) ? INVALID_STYLE : undefined}
                          >
                            <Table.Td>{m + 1}</Table.Td>
                            {fields.map((f) => (
                              <Table.Td key={f}>{memberField(f, t, m)}</Table.Td>
                            ))}
                          </Table.Tr>
                        ))}
                      </Table.Tbody>
                    </Table>
                  </Table.ScrollContainer>
                </Card>
              ))}
            </Stack>
          )}

          <Group>
            <Anchor component={Link} to={setupPath(doc.id, 1)} size="sm">
              Back to Stage 1
            </Anchor>
            {!locked && (
              <Button
                type="submit"
                loading={busy || engineStatus.state === "loading"}
                disabled={engineStatus.state === "failed"}
              >
                {single ? "Start match" : "Continue"}
              </Button>
            )}
          </Group>
        </Stack>
      </form>
      <CalculatorDrawer opened={calculatorOpen} onClose={() => setCalculatorOpen(false)} />
    </>
  );
}
