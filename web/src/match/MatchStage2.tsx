import {
  Alert,
  Anchor,
  Button,
  Card,
  Group,
  Loader,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { useCurrentEvent } from "../app/currentEvent";
import { setupLocked, setupPath } from "../app/guards";
import { useServices } from "../app/services";
import { useFormDraft, type FormDraft } from "../app/useFormDraft";
import { CalculatorDrawer } from "../components/CalculatorForm";
import { EngineError } from "../engine/client";
import type { Options, SingleMatchDocument, Stage2Field, Stage2Row } from "../engine/types";
import { useBridgeQuery } from "../engine/useBridgeQuery";
import { useEngineStatus } from "../engine/useEngineStatus";
import { bestBowstyle, startsWith } from "../setup/bowstyle";
import { isTeamEvent } from "../app/teams";
import { HelpPanel } from "../help/HelpPanel";
import { SetupShell } from "../setup/SetupShell";
import { TeamStage2 } from "../setup/TeamStage2";

/** Stage 2's draft: the two rows as typed. */
export interface MatchStage2Draft {
  rows: Stage2Row[];
}

/** A rejected submit: the bridge message, and the row (0-based) and field it names. */
interface RowError {
  message: string;
  row: number | null;
  field: Stage2Field | null;
}

const EMPTY_ROW: Stage2Row = { name: "", bowstyle: "", handicap: "" };

const FIELD_LABELS: Partial<Record<Stage2Field, string>> = {
  name: "Name",
  bowstyle: "Bowstyle",
  handicap: "Handicap",
  face_type: "Face type",
  face_cm: "Face size",
  distance: "Distance",
};

/** The offending competitor's highlight, as the round robin's Stage 2 does. */
const INVALID_STYLE = {
  backgroundColor: "var(--mantine-color-red-light)",
  outline: "2px solid var(--mantine-color-red-filled)",
  outlineOffset: -2,
};

/**
 * The two rows as stored in the document, in the form's shape.
 *
 * @param doc - The single match document.
 * @returns Two rows (empty before Stage 2 is done).
 */
function rowsFromDocument(doc: SingleMatchDocument): Stage2Row[] {
  return [0, 1].map((i) => {
    const archer = doc.archers[i];
    if (archer === undefined) return EMPTY_ROW;
    return {
      name: archer.name,
      bowstyle: archer.bowstyle,
      handicap: archer.handicap,
      ...(archer.target === null
        ? {}
        : {
            distance: archer.target.distance_key,
            face_cm: archer.target.face_cm,
            face_type: archer.target.face_type,
          }),
    };
  });
}

/**
 * `#/e/:id/setup/2` of a single match (UISpec.md 7.3, Single match setup): the two competitors,
 * with the round robin's fields and checks (the bridge's `apply_stage2`). "Start match" starts the
 * first match and opens the match page. Values are kept as a draft; read-only once started.
 *
 * @param props.doc - The single match document.
 * @returns The view.
 */
export function MatchStage2({ doc }: { doc: SingleMatchDocument }) {
  return isTeamEvent(doc) ? <TeamStage2 doc={doc} /> : <IndividualMatchStage2 doc={doc} />;
}

/**
 * Stage 2 of a match between two archers.
 *
 * @param props.doc - The single match document.
 * @returns The view.
 */
function IndividualMatchStage2({ doc }: { doc: SingleMatchDocument }) {
  const draft = useFormDraft<MatchStage2Draft>(doc.id, "stage2");
  const options = useBridgeQuery("options", {});
  let body: ReactNode;
  if (options.state === "error") {
    body = (
      <Alert color="red" title="Stage 2 cannot load">
        {options.error.message}
      </Alert>
    );
  } else if (!draft.loaded || options.state !== "ok") {
    body = <Loader role="status" aria-label="Loading the form" />;
  } else {
    const rows = setupLocked(doc)
      ? rowsFromDocument(doc)
      : (draft.draft?.rows ?? rowsFromDocument(doc));
    body = (
      <MatchStage2Form
        doc={doc}
        draft={draft}
        options={options.data}
        initial={{ rows: [0, 1].map((i) => rows[i] ?? EMPTY_ROW) }}
      />
    );
  }
  return (
    <SetupShell doc={doc} stage={2}>
      {body}
    </SetupShell>
  );
}

/**
 * The form once the draft and the option lists have loaded.
 *
 * @param props.doc - The single match document.
 * @param props.draft - The form's draft.
 * @param props.options - The bridge's option lists.
 * @param props.initial - The values to start from.
 * @returns The form.
 */
function MatchStage2Form({
  doc,
  draft,
  options,
  initial,
}: {
  doc: SingleMatchDocument;
  draft: FormDraft<MatchStage2Draft>;
  options: Options;
  initial: MatchStage2Draft;
}) {
  const { engine } = useServices();
  const { commit } = useCurrentEvent();
  const navigate = useNavigate();
  const engineStatus = useEngineStatus(engine);
  const [values, setValues] = useState(initial);
  const [error, setError] = useState<RowError | null>(null);
  const [busy, setBusy] = useState(false);
  const [calculatorOpen, setCalculatorOpen] = useState(false);
  const nameRefs = useRef<(HTMLInputElement | null)[]>([]);
  const locked = setupLocked(doc);
  const advanced = doc.setup.setup_mode === "advanced";
  const { defaults } = options;
  const roundName =
    "round" in doc.setup.target
      ? options.rounds
          .flatMap((group) => group.items)
          .find((item) => item.value === (doc.setup.target as { round: string }).round)?.label
      : undefined;

  function changeRow(index: number, changes: Partial<Stage2Row>) {
    const rows = values.rows.map((row, i) => (i === index ? { ...row, ...changes } : row));
    const next = { rows };
    setValues(next);
    draft.save(next);
  }

  // Advanced fields left untouched take the round robin form's defaults.
  const faceType = (row: Stage2Row) => row.face_type ?? defaults.face_type;
  const faceCm = (row: Stage2Row) => String(row.face_cm ?? defaults.face_cm);
  const distance = (row: Stage2Row) => row.distance ?? defaults.distance_key;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const archers = values.rows.map((row) => ({
      name: row.name,
      bowstyle: row.bowstyle,
      handicap: row.handicap,
      ...(advanced
        ? { distance: distance(row), face_cm: faceCm(row), face_type: faceType(row) }
        : {}),
    }));
    try {
      // A single match has no draw and no handicap updating: the bridge ignores both.
      const answer = await engine.call("apply_stage2", {
        doc,
        archers,
        updating: { update_handicaps: false },
        seed: 0,
      });
      if (!answer.ok) {
        setError({
          message: answer.error.message,
          row: answer.error.row ?? null,
          field: answer.error.field ?? null,
        });
        return;
      }
      if (!(await commit(answer.data.document))) return;
      await draft.discard();
      navigate(`/e/${encodeURIComponent(doc.id)}/match`);
    } catch (caught) {
      const message = caught instanceof EngineError ? caught.message : String(caught);
      setError({ message, row: null, field: null });
    } finally {
      setBusy(false);
    }
  }

  const invalid = (row: number, field: Stage2Field) =>
    error !== null && error.row === row && error.field === field;
  const rowInvalid = (row: number) => error !== null && error.row === row;

  /** Enter in the first name moves to the second's (the second's Enter submits). */
  function nameKeyDown(index: number, event: KeyboardEvent<HTMLInputElement>) {
    const next = nameRefs.current[index + 1];
    if (event.key === "Enter" && next) {
      event.preventDefault();
      next.focus();
    }
  }

  /**
   * One competitor's input for a field.
   *
   * @param field - The field.
   * @param index - The competitor (0 or 1).
   * @returns The input.
   */
  function input(field: Stage2Field, index: number): ReactNode {
    const row = values.rows[index];
    const label = FIELD_LABELS[field];
    // The visible label sits in the competitor's card; the accessible name says whose it is.
    const common = {
      label,
      "aria-label": `${label}, competitor ${index + 1}`,
      error: invalid(index, field),
      readOnly: locked,
    };
    switch (field) {
      case "name":
        return (
          <TextInput
            {...common}
            ref={(el) => {
              nameRefs.current[index] = el;
            }}
            value={String(row.name)}
            onChange={(e) => changeRow(index, { name: e.currentTarget.value })}
            onKeyDown={(e) => nameKeyDown(index, e)}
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
            onChange={(value) => changeRow(index, { bowstyle: value ?? "" })}
            onBlur={(e) => {
              // The box still holds what was typed: leaving it chooses the best match.
              const match = bestBowstyle(e.currentTarget.value, options.bowstyles);
              if (!locked && match !== null && match !== row.bowstyle) {
                changeRow(index, { bowstyle: match });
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
            onChange={(value) => changeRow(index, { handicap: value })}
          />
        );
      case "face_type":
        return (
          <Select
            {...common}
            data={options.face_types}
            value={faceType(row) || null}
            onChange={(value) => changeRow(index, { face_type: value ?? "" })}
          />
        );
      case "face_cm":
        return (
          <Select
            {...common}
            data={options.advanced_face_sizes.map((size) => ({
              value: String(size),
              label: `${size} cm`,
            }))}
            value={faceCm(row) || null}
            onChange={(value) => changeRow(index, { face_cm: value ?? "" })}
          />
        );
      default:
        return (
          <Select
            {...common}
            searchable
            data={options.distance_groups}
            value={distance(row) || null}
            onChange={(value) => changeRow(index, { distance: value ?? "" })}
          />
        );
    }
  }

  const fields: Stage2Field[] = advanced
    ? ["name", "bowstyle", "handicap", "face_type", "face_cm", "distance"]
    : ["name", "bowstyle", "handicap"];

  // The drawer stays outside the form: React events bubble through portals, so the calculator's
  // own submit would otherwise also submit this form.
  return (
    <>
      <form onSubmit={(event) => void submit(event)}>
        <Stack>
          <HelpPanel page="matchStage2" advanced={advanced} />
          <Text size="sm">
            {advanced ? (
              <>
                Enter the two competitors, and the target face type, face size and distance each
                shoots. A distance of up to 25 m / 25 yd counts as indoor and anything further as
                outdoor. The face type is used exactly as chosen, so a Compound archer who should
                score only the inner ring as 10 needs a compound face type.
              </>
            ) : (
              <>
                Enter the two competitors. Both shoot {roundName ?? "the chosen"} round; Compound
                archers shoot its compound version, where only the inner ring scores 10, if it has
                one.
              </>
            )}
          </Text>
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
              <Alert color="red" title="Please check the competitors" data-testid="stage2-error">
                {error.message}
              </Alert>
            )}
          </div>

          <SimpleGrid cols={{ base: 1, sm: 2 }} data-testid="competitor-cards">
            {values.rows.map((_, index) => (
              <Card
                key={index}
                withBorder
                padding="sm"
                data-invalid={rowInvalid(index) || undefined}
                style={rowInvalid(index) ? INVALID_STYLE : undefined}
              >
                <Text fw={600} size="sm" mb="xs">
                  Competitor {index + 1}
                </Text>
                <Stack gap="xs">
                  {fields.map((f) => (
                    <div key={f}>{input(f, index)}</div>
                  ))}
                </Stack>
              </Card>
            ))}
          </SimpleGrid>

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
                Start match
              </Button>
            )}
          </Group>
        </Stack>
      </form>
      <CalculatorDrawer opened={calculatorOpen} onClose={() => setCalculatorOpen(false)} />
    </>
  );
}
