import { Alert, Anchor, Card, Group, Loader, Stack, Text, Title } from "@mantine/core";
import { Link } from "react-router";
import { DownloadMenu } from "../components/ExportButtons";
import { usePageTitle } from "../components/usePageTitle";
import type { SingleMatchDocument, SingleMatchView } from "../engine/types";
import { useBridgeQuery } from "../engine/useBridgeQuery";
import { HelpPanel } from "../help/HelpPanel";
import { MatchTable } from "./MatchTable";

const MODE_TEXT = {
  start: "Starting handicaps",
  same: "Same handicaps as the match before",
  updated: "Updated handicaps",
} as const;

/**
 * One match of the series as a card: the handicaps it was shot with, the result line, the table
 * and, for individuals, the handicaps the match gives.
 *
 * @param props.match - The bridge's view of the match.
 * @returns The card.
 */
function MatchCard({ match }: { match: SingleMatchView }) {
  const [a, b] = match.competitors;
  return (
    <Card withBorder data-testid="series-match">
      <Stack gap="xs">
        <Group justify="space-between" align="baseline">
          <Title order={2} size="h4">
            Match {match.match_number}
          </Title>
          <Text size="sm" c="dimmed">
            {MODE_TEXT[match.handicap_mode]}
          </Text>
        </Group>
        {a.members !== undefined && (
          <Text size="sm" data-testid="series-members">
            {[a, b]
              .map(
                (c) =>
                  `${c.name}: ${(c.members ?? []).map((m) => `${m.name} (${m.handicap})`).join(", ")}`,
              )
              .join(" · ")}
          </Text>
        )}
        {a.handicap !== undefined && (
          <Text size="sm" data-testid="series-handicaps">
            Handicaps used: {a.name} {a.handicap}, {b.name} {b.handicap}
          </Text>
        )}
        <Text size="sm" fw={600} data-testid="series-result">
          {match.result_line ?? "Not decided yet."}
        </Text>
        <MatchTable view={match} />
        {match.match_handicaps !== null && match.decided && (
          <Text size="sm" c="dimmed">
            Match handicaps (from this match): {a.name} {match.match_handicaps[0]}, {b.name}{" "}
            {match.match_handicaps[1]}
          </Text>
        )}
      </Stack>
    </Card>
  );
}

/**
 * `#/e/:id/series`: the series tally, then one card per match, latest first (UISpec.md 7.3,
 * Single match results), with the Download menu.
 *
 * @param props.doc - The single match document.
 * @returns The view.
 */
export function SeriesResultsPage({ doc }: { doc: SingleMatchDocument }) {
  const results = useBridgeQuery("series_results", { doc }, true);
  usePageTitle("Results");
  if (results.state === "loading") return <Loader role="status" aria-label="Loading the results" />;
  if (results.state === "error") {
    return (
      <Alert color="red" title="The results cannot load">
        {results.error.message}
      </Alert>
    );
  }
  const { tally, matches } = results.data;
  const id = encodeURIComponent(doc.id);
  return (
    <Stack>
      <HelpPanel page="series" />
      <Group justify="space-between" align="flex-start">
        <div>
          <Title order={1}>Match results</Title>
          <Text size="sm" data-testid="series-tally">
            {matches.length > 1 ? `Series: ${tally.text}` : tally.text}
          </Text>
          <Anchor component={Link} to={`/e/${id}/match`} size="sm">
            Back to the match
          </Anchor>
        </div>
        <DownloadMenu doc={doc} />
      </Group>
      {[...matches].reverse().map((match) => (
        <MatchCard key={match.match_number} match={match} />
      ))}
    </Stack>
  );
}
