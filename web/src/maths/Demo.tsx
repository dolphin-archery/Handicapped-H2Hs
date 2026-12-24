import {
  Alert,
  Group,
  Loader,
  NumberInput,
  Select,
  SimpleGrid,
  Skeleton,
  Stack,
  Text,
} from "@mantine/core";
import { useMemo, useState } from "react";
import type { MathsDemo } from "../engine/types";
import { useBridgeQuery } from "../engine/useBridgeQuery";
import { HelpPanel } from "../help/HelpPanel";
import { useFieldHelp, useHelpInputProps } from "../help/useHelp";
import { Figure } from "./Figure";
import { StaticChart, type FigureSeries } from "./StaticChart";

/** The demo's values as typed: a number, or the empty string while the field is empty. */
type Field = number | string;

/**
 * The chart's series for the demo's answer.
 *
 * @param demo - The `maths_demo` result.
 * @returns Both archers' curves, with the area up to each score shaded and marked when a score is
 *   given.
 */
function demoSeries(demo: MathsDemo): FigureSeries[] {
  return (
    [
      ["a", "Archer A", demo.a],
      ["b", "Archer B", demo.b],
    ] as const
  ).map(([color, name, archer]) => ({
    label: `${name} (handicap ${archer.handicap})`,
    color,
    points: archer.distribution,
    shaded:
      archer.score === null ? undefined : archer.distribution.filter((p) => p.x <= archer.score!),
    marker: archer.score ?? undefined,
  }));
}

/**
 * The live demo of How it works (UISpec.md 7.3, `maths_demo`): choose a round and two handicaps
 * (and, if you like, the two scores shot) and see both pass distributions, their averages, the
 * scores' percentiles and who would win. All numbers come from the engine; while it starts, the
 * panel shows a loading state and the rest of the page is unaffected.
 *
 * @returns The panel.
 */
export function Demo() {
  const lists = useBridgeQuery("options", {});
  const fh = useFieldHelp();
  const hw = useHelpInputProps();
  const options = lists.state === "ok" ? lists.data : null;
  const [round, setRound] = useState<string | null>(null);
  const [handicapA, setHandicapA] = useState<Field>(30);
  const [handicapB, setHandicapB] = useState<Field>(50);
  const [arrows, setArrows] = useState<Field>(12);
  const [scoreA, setScoreA] = useState<Field>("");
  const [scoreB, setScoreB] = useState<Field>("");
  const chosen = round ?? options?.defaults.round ?? null;
  const roundArrows = options !== null && chosen !== null ? options.round_arrows[chosen] : 12;

  const payload = useMemo(() => {
    if (chosen === null || typeof handicapA !== "number" || typeof handicapB !== "number") {
      return null;
    }
    if (typeof arrows !== "number") return null;
    return {
      round_codename: chosen,
      handicap_a: handicapA,
      handicap_b: handicapB,
      n_arrows: Math.min(arrows, roundArrows),
      score_a: typeof scoreA === "number" ? scoreA : null,
      score_b: typeof scoreB === "number" ? scoreB : null,
    };
  }, [chosen, handicapA, handicapB, arrows, roundArrows, scoreA, scoreB]);
  const demo = useBridgeQuery("maths_demo", payload, true);
  const series = useMemo(() => (demo.state === "ok" ? demoSeries(demo.data) : null), [demo]);

  const maxHandicap = options?.max_handicap ?? 150;
  const handicapProps = {
    min: options?.min_handicap ?? 0,
    max: maxHandicap,
    decimalScale: 1,
    allowNegative: false,
    inputMode: "decimal" as const,
    clampBehavior: "strict" as const,
  };
  const scoreProps = {
    min: 0,
    allowDecimal: false,
    allowNegative: false,
    inputMode: "numeric" as const,
    hideControls: true,
  };

  return (
    <Stack gap="sm" data-testid="maths-demo">
      <HelpPanel page="maths" />
      {lists.state === "loading" && (
        <Group gap="xs" role="status" aria-label="Loading the demo">
          <Loader size="sm" />
          <Text size="sm" c="dimmed">
            The demo is waiting for its calculations to start. The rest of this page does not need
            them.
          </Text>
        </Group>
      )}
      {lists.state === "error" && <Alert color="red">{lists.error.message}</Alert>}
      <Select
        label="Round"
        description={fh("demo_round")}
        searchable
        allowDeselect={false}
        maxDropdownHeight={320}
        data={options?.rounds ?? []}
        value={chosen}
        placeholder={options === null ? "Loading..." : "Choose a round"}
        disabled={options === null}
        nothingFoundMessage="No round matches"
        onChange={(value) => value !== null && setRound(value)}
      />
      <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm">
        <NumberInput
          label="Archer A handicap"
          description={fh("demo_handicap")}
          {...hw}
          value={handicapA}
          onChange={setHandicapA}
          {...handicapProps}
        />
        <NumberInput
          label="Archer B handicap"
          description={fh("demo_handicap")}
          {...hw}
          value={handicapB}
          onChange={setHandicapB}
          {...handicapProps}
        />
        <NumberInput
          label="Archer A score (optional)"
          description={fh("demo_score")}
          {...hw}
          value={scoreA}
          onChange={setScoreA}
          max={demo.state === "ok" ? demo.data.max_score : undefined}
          {...scoreProps}
        />
        <NumberInput
          label="Archer B score (optional)"
          description={fh("demo_score")}
          {...hw}
          value={scoreB}
          onChange={setScoreB}
          max={demo.state === "ok" ? demo.data.max_score : undefined}
          {...scoreProps}
        />
        <NumberInput
          label="Arrows in the pass"
          description={fh("demo_arrows")}
          {...hw}
          value={arrows}
          onChange={setArrows}
          min={1}
          max={roundArrows}
          allowDecimal={false}
          allowNegative={false}
          inputMode="numeric"
          clampBehavior="strict"
        />
      </SimpleGrid>
      {payload === null && lists.state !== "loading" && (
        <Text size="sm" c="dimmed">
          Enter both handicaps and the number of arrows to see the curves.
        </Text>
      )}
      {demo.state === "error" && <Alert color="red">{demo.error.message}</Alert>}
      {demo.state === "loading" && payload !== null && (
        <Skeleton height={260} aria-hidden data-testid="demo-chart-loading" />
      )}
      {demo.state === "ok" && series !== null && (
        <Figure
          caption={`Each curve is how likely each ${demo.data.n_arrows}-arrow pass score is at ${demo.data.round}${
            demo.data.a.score !== null || demo.data.b.score !== null
              ? "; the shaded area up to a score is its percentile"
              : ""
          }.`}
        >
          <StaticChart
            series={series}
            xTitle="Pass score"
            xMin={demo.data.x_min}
            xMax={demo.data.x_max}
            label={`Score distributions at ${demo.data.round}: archer A, handicap ${demo.data.a.handicap}, averaging ${demo.data.a.mean_text}, and archer B, handicap ${demo.data.b.handicap}, averaging ${demo.data.b.mean_text}.`}
          />
        </Figure>
      )}
      {demo.state === "ok" && (
        <Stack gap={4} aria-live="polite" data-testid="demo-results">
          <Text data-testid="demo-mean-a">
            Archer A, handicap {demo.data.a.handicap}: average {demo.data.a.mean_text}
            {demo.data.a.score !== null &&
              `; a score of ${demo.data.a.score} is at percentile ${demo.data.a.percentile_text}`}
            .
          </Text>
          <Text data-testid="demo-mean-b">
            Archer B, handicap {demo.data.b.handicap}: average {demo.data.b.mean_text}
            {demo.data.b.score !== null &&
              `; a score of ${demo.data.b.score} is at percentile ${demo.data.b.percentile_text}`}
            .
          </Text>
          {demo.data.summary !== null && (
            <Alert color="blue" data-testid="demo-winner">
              {demo.data.summary}
            </Alert>
          )}
          {demo.data.summary === null && (
            <Text size="sm" c="dimmed">
              Enter both scores to see who would win the pass.
            </Text>
          )}
        </Stack>
      )}
    </Stack>
  );
}
