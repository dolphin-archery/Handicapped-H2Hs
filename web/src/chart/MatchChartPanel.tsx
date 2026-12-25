import {
  Accordion,
  Alert,
  Anchor,
  Loader,
  Stack,
  Text,
  Title,
  useComputedColorScheme,
} from "@mantine/core";
import { useMemo } from "react";
import { Link } from "react-router";
import type { EventDocument, MatchChartData } from "../engine/types";
import { useBridgeQuery } from "../engine/useBridgeQuery";
import { DistributionChart } from "./MatchChart";
import { matchDatasets, SERIES_COLORS } from "./chartSetup";

/**
 * A single match's chart (the bridge's `match_chart`): both competitors' score distributions and
 * a dashed marker per set ("S1", "S2", ...) in the set system, or one total marker ("T") per
 * competitor in the cumulative system.
 *
 * @param props.data - The `match_chart` payload.
 * @returns The chart.
 */
export function MatchPlot({ data }: { data: MatchChartData }) {
  const scheme = useComputedColorScheme("light");
  const datasets = useMemo(() => matchDatasets(data, SERIES_COLORS[scheme]), [data, scheme]);
  return (
    <DistributionChart
      datasets={datasets}
      xMin={data.x_min}
      xMax={data.x_max}
      yMax={data.y_max}
      xTitle={data.system === "sets" ? "Set score" : `Total score (${data.arrows} arrows)`}
      label={`Score distributions: ${data.competitor_a.legend} and ${data.competitor_b.legend}`}
      testId="match-chart"
    />
  );
}

/**
 * The chart panel of the match page (UISpec.md 7.3, Single match scoring): heading, a line saying
 * what is plotted, the chart and "How the match is decided". Loads `match_chart`, so it follows
 * every entered set or end.
 *
 * @param props.doc - The single match document.
 * @param props.matchIndex - The match's 0-based index in the series.
 * @returns The panel.
 */
export function MatchChartPanel({ doc, matchIndex }: { doc: EventDocument; matchIndex: number }) {
  const chart = useBridgeQuery("match_chart", { doc, match_index: matchIndex }, true);
  return (
    <Stack gap="sm" data-testid="chart-panel">
      <Title order={2} size="h3">
        Score distributions
      </Title>
      {chart.state === "loading" && <Loader role="status" aria-label="Loading the chart" />}
      {chart.state === "error" && <Alert color="red">{chart.error.message}</Alert>}
      {chart.state === "ok" && (
        <>
          <Text size="sm" c="dimmed" data-testid="chart-caption">
            {chart.data.system === "sets"
              ? `One set of ${chart.data.arrows} arrows. Each dashed line is a set shot (S1, S2, ...).`
              : `The arrows shot so far (${chart.data.arrows}). The dashed line T is each competitor's running total.`}
          </Text>
          <MatchPlot data={chart.data} />
        </>
      )}
      <Accordion variant="contained">
        <Accordion.Item value="maths">
          <Accordion.Control>How the match is decided</Accordion.Control>
          <Accordion.Panel>
            <Text size="sm" mb="xs">
              A competitor&apos;s handicap sets how well they are expected to shoot: the coloured
              curves show the scores each is expected to shoot, and the dashed vertical lines show
              the scores they actually shot.
            </Text>
            <Text size="sm">
              A <strong>percentile</strong> says how good a score is for that competitor&apos;s
              handicap. In the set system the higher percentile wins each set; in the cumulative
              system the higher percentile of the total wins the match.
            </Text>
            <Text size="sm" mt="xs">
              <Anchor component={Link} to="/maths" size="sm">
                Read how it works in full
              </Anchor>
            </Text>
          </Accordion.Panel>
        </Accordion.Item>
      </Accordion>
    </Stack>
  );
}
