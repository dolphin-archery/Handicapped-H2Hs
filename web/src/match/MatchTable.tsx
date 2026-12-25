import { Button, Group, Table, Text } from "@mantine/core";
import type { SingleMatchView } from "../engine/types";

/** What the shoot-off's deciding step is called in words. */
const SHOOT_OFF_STEP: Record<string, string> = {
  percentile: "higher percentile",
  score: "higher score",
  closest: "closest to the middle",
};

/**
 * The match table of a single match (UISpec.md 7.3, Single match scoring): one row per set or
 * end, then the shoot-off if there was one. Set system: each set's scores, percentiles and the
 * set points so far; cumulative: each end's score, the running total and its percentile. Values
 * are the bridge's text. The latest set or end (and the shoot-off) can be corrected with Edit.
 *
 * @param props.view - The bridge's view of the match.
 * @param props.onEdit - Called with the 0-based index of the latest set or end to correct; omit
 *   for a read-only table.
 * @param props.onEditShootOff - Called to correct the shoot-off; omit for a read-only table.
 * @returns The table and the shoot-off line.
 */
export function MatchTable({
  view,
  onEdit,
  onEditShootOff,
}: {
  view: SingleMatchView;
  onEdit?: (index: number) => void;
  onEditShootOff?: () => void;
}) {
  const [a, b] = view.competitors;
  const sets = view.settings.system === "sets";
  const shootOff = view.shoot_off;
  const editable = onEdit !== undefined;
  return (
    <>
      {view.rows.length === 0 ? (
        <Text size="sm" c="dimmed" data-testid="match-table-empty">
          No {view.end_name.toLowerCase()}s entered yet.
        </Text>
      ) : (
        <Table.ScrollContainer
          minWidth={sets ? 440 : 520}
          scrollAreaProps={{
            // Focusable, so the keyboard can scroll the table sideways (axe: scrollable-region-focusable).
            viewportProps: {
              tabIndex: 0,
              role: "region",
              "aria-label": "Match table (scrolls sideways)",
            },
          }}
        >
          <Table data-testid="match-table" verticalSpacing="xs" horizontalSpacing="xs">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{view.end_name}</Table.Th>
                {sets ? (
                  <>
                    <Table.Th>{a.name} score</Table.Th>
                    <Table.Th>{a.name} percentile</Table.Th>
                    <Table.Th>{b.name} score</Table.Th>
                    <Table.Th>{b.name} percentile</Table.Th>
                    <Table.Th>Set points</Table.Th>
                  </>
                ) : (
                  <>
                    <Table.Th>{a.name} end</Table.Th>
                    <Table.Th>{a.name} total</Table.Th>
                    <Table.Th>{a.name} total percentile</Table.Th>
                    <Table.Th>{b.name} end</Table.Th>
                    <Table.Th>{b.name} total</Table.Th>
                    <Table.Th>{b.name} total percentile</Table.Th>
                  </>
                )}
                {editable && <Table.Th />}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {view.rows.map((row) => (
                <Table.Tr key={row.number}>
                  <Table.Td>{row.number}</Table.Td>
                  {sets ? (
                    <>
                      <Table.Td>{row.scores[0]}</Table.Td>
                      <Table.Td>{row.percentiles[0]}</Table.Td>
                      <Table.Td>{row.scores[1]}</Table.Td>
                      <Table.Td>{row.percentiles[1]}</Table.Td>
                      <Table.Td>
                        {row.running[0]}-{row.running[1]}
                      </Table.Td>
                    </>
                  ) : (
                    <>
                      <Table.Td>{row.scores[0]}</Table.Td>
                      <Table.Td>{row.running[0]}</Table.Td>
                      <Table.Td>{row.percentiles[0]}</Table.Td>
                      <Table.Td>{row.scores[1]}</Table.Td>
                      <Table.Td>{row.running[1]}</Table.Td>
                      <Table.Td>{row.percentiles[1]}</Table.Td>
                    </>
                  )}
                  {editable && (
                    <Table.Td>
                      {view.correctable_index === row.number - 1 && (
                        <Button
                          size="compact-xs"
                          variant="default"
                          aria-label={`Edit ${row.label}`}
                          onClick={() => onEdit(row.number - 1)}
                        >
                          Edit
                        </Button>
                      )}
                    </Table.Td>
                  )}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {shootOff !== null && (
        <Group gap="xs" align="baseline" data-testid="shoot-off-line">
          <Text size="sm">
            Shoot-off: {a.name} {shootOff.scores[0]} ({shootOff.percentiles[0]}), {b.name}{" "}
            {shootOff.scores[1]} ({shootOff.percentiles[1]});{" "}
            {view.competitors[shootOff.winner].name} wins (
            {SHOOT_OFF_STEP[shootOff.decided_by] ?? shootOff.decided_by}).
          </Text>
          {onEditShootOff !== undefined && view.shoot_off_correctable && (
            <Button
              size="compact-xs"
              variant="default"
              aria-label="Edit the shoot-off"
              onClick={onEditShootOff}
            >
              Edit
            </Button>
          )}
        </Group>
      )}
    </>
  );
}
