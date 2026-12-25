import {
  Accordion,
  Alert,
  Anchor,
  Box,
  Checkbox,
  Loader,
  Stack,
  Text,
  Title,
  useComputedColorScheme,
} from "@mantine/core";
import { Chart } from "chart.js";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import type { EventDocument, PairChart } from "../engine/types";
import { useBridgeQuery } from "../engine/useBridgeQuery";
import { isTeamEvent } from "../app/teams";
import {
  markerLabels,
  pairDatasets,
  registerPairChart,
  SERIES_COLORS,
  type PairDataset,
} from "./chartSetup";

/** Axis text and grid colours per colour scheme. */
const AXIS_COLORS = {
  light: { text: "#495057", grid: "rgba(0, 0, 0, 0.1)" },
  dark: { text: "#c9c9c9", grid: "rgba(255, 255, 255, 0.12)" },
} as const;

/**
 * A distribution chart: the datasets' curves and dashed score markers, drawn with Chart.js. Redraws
 * when the datasets or the colour scheme change; resizes with its container.
 *
 * @param props.datasets - The curves and markers (build with `useMemo`: a new array redraws).
 * @param props.xMin - The x axis' lower end, from the payload.
 * @param props.xMax - The x axis' upper end, from the payload.
 * @param props.yMax - The y axis' upper end, from the payload.
 * @param props.xTitle - The x axis' title.
 * @param props.label - The accessible description of the chart.
 * @param props.testId - The canvas' test id.
 * @returns The chart.
 */
export function DistributionChart({
  datasets,
  xMin,
  xMax,
  yMax,
  xTitle,
  label,
  testId,
}: {
  datasets: PairDataset[];
  xMin: number;
  xMax: number;
  yMax: number;
  xTitle: string;
  label: string;
  testId: string;
}) {
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const scheme = useComputedColorScheme("light");

  useEffect(() => {
    if (canvas.current === null) return;
    registerPairChart();
    const axis = AXIS_COLORS[scheme];
    const scale = (title: string) => ({
      title: { display: true, text: title, color: axis.text },
      ticks: { color: axis.text },
      grid: { color: axis.grid },
    });
    const chart = new Chart(canvas.current, {
      type: "line",
      data: { datasets },
      plugins: [markerLabels],
      options: {
        parsing: false,
        responsive: true,
        maintainAspectRatio: true,
        aspectRatio: 1.6,
        animation: false,
        plugins: {
          legend: {
            // Only the two curves (named with their handicaps); markers are labelled on the chart.
            labels: {
              color: axis.text,
              filter: (item, chartData) =>
                !(chartData.datasets[item.datasetIndex ?? 0] as PairDataset).isMarker,
            },
          },
        },
        scales: {
          x: { type: "linear", min: xMin, max: xMax, ...scale(xTitle) },
          y: { min: 0, max: yMax, ...scale("Probability") },
        },
        interaction: { mode: "nearestCurveX", intersect: false },
      },
    });
    return () => chart.destroy();
  }, [datasets, xMin, xMax, yMax, xTitle, scheme]);

  return (
    <Box pos="relative" w="100%">
      <canvas ref={canvas} data-testid={testId} role="img" aria-label={label} />
    </Box>
  );
}

/**
 * The pair chart (port of h2h/static/match_chart.js): both distribution curves and the score
 * markers, drawn from the bridge's `pair_chart` payload only.
 *
 * @param props.data - The `pair_chart` payload.
 * @param props.showPrevious - Also mark every earlier pass of both archers.
 * @param props.shared - Mark the passes the pair shot against each other, not just the current one.
 * @returns The chart.
 */
export function MatchChart({
  data,
  showPrevious,
  shared = false,
}: {
  data: PairChart;
  showPrevious: boolean;
  shared?: boolean;
}) {
  const scheme = useComputedColorScheme("light");
  const datasets = useMemo(
    () => pairDatasets(data, showPrevious, SERIES_COLORS[scheme], shared),
    [data, showPrevious, shared, scheme],
  );
  return (
    <DistributionChart
      datasets={datasets}
      xMin={data.x_min}
      xMax={data.x_max}
      yMax={data.y_max}
      xTitle="Pass score"
      label={`Score distributions: ${data.archer_a.legend} and ${data.archer_b.legend}`}
      testId="pair-chart"
    />
  );
}

/**
 * The chart panel for two archers (the Flask `_pair_chart.html`): heading, the "Show previous
 * passes' scores too" checkbox, the chart, and "How the winner is decided" in a collapsible
 * section. Loads its data with the bridge's `pair_chart`.
 *
 * @param props.doc - The event document.
 * @param props.a - The first archer's schedule position.
 * @param props.b - The second archer's schedule position.
 * @param props.shared - Mark by default every pass the pair shot against each other (Results).
 * @returns The panel.
 */
export function PairChartPanel({
  doc,
  a,
  b,
  shared = false,
}: {
  doc: EventDocument;
  a: number;
  b: number;
  shared?: boolean;
}) {
  const chart = useBridgeQuery("pair_chart", { doc, a, b }, true);
  const [showPrevious, setShowPrevious] = useState(false);
  return (
    <Stack gap="sm" data-testid="chart-panel">
      <Title order={2} size="h3">
        Score distributions
      </Title>
      <Checkbox
        label="Show previous passes' scores too"
        checked={showPrevious}
        onChange={(event) => setShowPrevious(event.currentTarget.checked)}
      />
      {chart.state === "loading" && <Loader role="status" aria-label="Loading the chart" />}
      {chart.state === "error" && <Alert color="red">{chart.error.message}</Alert>}
      {chart.state === "ok" && (
        <MatchChart data={chart.data} showPrevious={showPrevious} shared={shared} />
      )}
      <Accordion variant="contained">
        <Accordion.Item value="maths">
          <Accordion.Control>How the winner is decided</Accordion.Control>
          <Accordion.Panel>
            <Text size="sm" mb="xs">
              {isTeamEvent(doc)
                ? "A team's score is the total of all its members' arrows, and their handicaps set how well the team is expected to shoot. The coloured curves show the scores each team is expected to shoot, and the dashed vertical lines show the scores they actually shot."
                : "An archer's handicap sets how well they are expected to shoot. The coloured curves show the scores each archer is expected to shoot, and the dashed vertical lines show the scores they actually shot."}
            </Text>
            <Text size="sm">
              A <strong>percentile</strong> says how good a score is for{" "}
              {isTeamEvent(doc)
                ? "that team, given its members' handicaps"
                : "that archer's handicap"}
              : it is the chance of scoring that much or less. Whoever has the higher percentile did
              better for their handicap{isTeamEvent(doc) ? "s" : ""} and wins the pass.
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
