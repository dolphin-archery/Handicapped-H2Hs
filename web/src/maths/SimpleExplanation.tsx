import { SimpleGrid, Text, Title } from "@mantine/core";
import type { ReactNode } from "react";
import { Figure } from "./Figure";
import data from "./figures.json";
import { StaticChart } from "./StaticChart";
import { TargetDiagram } from "./TargetDiagram";

const [low, high] = data.curves;
const [lowCentred, highCentred] = data.centred;
const [lowPct, highPct] = data.percentiles;
const [lowGroup, highGroup] = data.target.groups;

const SPREAD_SERIES = [
  { label: `Handicap ${low.handicap}`, color: "a" as const, points: low.points },
  { label: `Handicap ${high.handicap}`, color: "b" as const, points: high.points },
];
const CENTRED_SERIES = [
  { label: `Handicap ${lowCentred.handicap}`, color: "a" as const, points: lowCentred.points },
  { label: `Handicap ${highCentred.handicap}`, color: "b" as const, points: highCentred.points },
];

/**
 * The simple explanation of How it works (UISpec.md 7.3): plain words and a figure for each idea,
 * no equations. The figures draw the committed data of `figures.json` (decision D20); the numbers
 * quoted in the text come from the same file.
 *
 * @param props.demo - The live demo, placed after the percentile method (it needs the engine, so
 *   the page supplies it and the text and figures here never wait for it).
 * @returns The sections, to sit inside the page's `Stack`.
 */
export function SimpleExplanation({ demo }: { demo?: ReactNode }) {
  return (
    <>
      <Title order={2}>What a handicap is</Title>
      <Text>
        An Archery GB handicap is a number from 0 to 150 that describes how well an archer shoots.
        The lower the number, the better the archer. Every round has a table of the score an archer
        of each handicap is expected to shoot, so one number can be used across rounds, bowstyles
        and ages.
      </Text>
      <Text>
        That makes it useful for fair competition: a beginner shooting a personal best and an
        experienced archer having an ordinary day can each be judged against what is normal for
        them, rather than against each other&apos;s raw scores.
      </Text>

      <Title order={2}>A handicap predicts a spread of scores</Title>
      <Text>
        No archer shoots the same score every time. The handicap scheme describes each archer by how
        widely their arrows scatter around the gold: every extra handicap point makes the scatter
        3.5% wider, so a handicap of 50 scatters about twice as widely as a handicap of 30.
      </Text>
      <Figure
        caption={`Where arrows land at ${data.round} for handicap ${lowGroup.handicap} and handicap ${highGroup.handicap}. Each dot is one arrow's centre; the dots are positions the model considers typical, not real shots. About two thirds of arrows land within ${lowGroup.sigma_text} cm of the middle at handicap ${lowGroup.handicap} and within ${highGroup.sigma_text} cm at handicap ${highGroup.handicap}.`}
      >
        <SimpleGrid cols={2} spacing="xs">
          {[
            { group: lowGroup, color: "a" as const },
            { group: highGroup, color: "b" as const },
          ].map(({ group, color }) => (
            <TargetDiagram
              key={group.handicap}
              rings={data.target.ring_diameters_cm}
              arrowRadius={data.target.arrow_radius_cm}
              arrows={group.arrows}
              color={color}
              label={`A target face with ${group.arrows.length} arrows scattered around the gold for handicap ${group.handicap}: about two thirds land within ${group.sigma_text} cm of the middle.`}
            />
          ))}
        </SimpleGrid>
      </Figure>
      <Text>
        From the scatter of the arrows, the scheme works out how likely each score is for one arrow,
        and so for a whole pass of {data.arrows_per_pass} arrows. The result is not one score but a
        spread of possible scores, with an average and a width. A handicap {low.handicap} archer
        averages {low.mean_text} out of {data.max_pass_score} and is usually within a few points of
        that; a handicap {high.handicap} archer averages {high.mean_text} and varies about twice as
        much.
      </Text>
      <Figure
        caption={`How likely each pass score is for ${data.arrows_per_pass} arrows at ${data.round}. The higher the handicap, the lower the average and the wider the spread.`}
      >
        <StaticChart
          series={SPREAD_SERIES}
          xTitle="Pass score"
          label={`The chance of each ${data.arrows_per_pass}-arrow pass score for handicap ${low.handicap}, averaging ${low.mean_text} with a narrow spread, and handicap ${high.handicap}, averaging ${high.mean_text} with a spread about twice as wide.`}
        />
      </Figure>

      <Title order={2}>Why adding points does not work</Title>
      <Text>
        A common idea is to give the weaker archer a fixed number of bonus points. That can bring
        the averages level, but it ignores the spread. The weaker archer&apos;s results are far more
        variable, so the same number of points above or below their average is routine for them and
        rare for the stronger archer. A fixed bonus treats the two as the same.
      </Text>
      <Figure
        caption={`The same two distributions, each moved so that its average is zero. The handicap ${high.handicap} archer's curve is about twice as wide: ${high.std_text} points typical variation, against ${low.std_text}.`}
      >
        <StaticChart
          series={CENTRED_SERIES}
          xTitle="Pass score relative to the archer's own average"
          label={`The two score distributions of the previous figure moved to the same average: handicap ${low.handicap} is narrow, with typical variation of ${low.std_text} points, and handicap ${high.handicap} is about twice as wide, with ${high.std_text} points.`}
        />
      </Figure>

      <Title order={2}>The percentile method</Title>
      <Text>
        Instead, the app compares each archer with their own spread. The <strong>percentile</strong>{" "}
        of a score is the share of passes that archer would score that much or less, given their
        handicap: the shaded area under their curve, up to the score shot. A higher percentile means
        a better pass for that archer&apos;s handicap, and the archer with the higher percentile
        wins the pass.
      </Text>
      <Figure
        caption={`Archer A (handicap ${lowPct.handicap}) shoots ${lowPct.score}, below their average of ${lowPct.mean_text}: only ${lowPct.percentile_text} of their passes would be that low or lower. Archer B (handicap ${highPct.handicap}) shoots ${highPct.score}, ${lowPct.score - highPct.score} points fewer but above their average of ${highPct.mean_text}: ${highPct.percentile_text}. B wins the pass.`}
      >
        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
          {[
            { entry: lowPct, color: "a" as const, name: "Archer A" },
            { entry: highPct, color: "b" as const, name: "Archer B" },
          ].map(({ entry, color, name }) => (
            <StaticChart
              key={entry.handicap}
              series={[
                {
                  label: `${name} (handicap ${entry.handicap})`,
                  color,
                  points: entry.points,
                  shaded: entry.shaded,
                  marker: entry.score,
                },
              ]}
              xTitle="Pass score"
              label={`${name}, handicap ${entry.handicap}: the score distribution with the area up to the score shot, ${entry.score}, shaded. That area is ${entry.percentile_text} of the total.`}
            />
          ))}
        </SimpleGrid>
      </Figure>
      <Text>
        If both archers shoot exactly as their handicaps predict, each has an equal chance of
        winning, however different the handicaps are. A pass is won by doing better than your own
        handicap expects, not by having the better handicap.
      </Text>

      {demo !== undefined && (
        <>
          <Title order={2}>Try it yourself</Title>
          <Text>
            Pick a round and two handicaps, and see both curves, each archer&apos;s average and who
            would win. Enter the two scores to see their percentiles. The curves are worked out by
            the same engine that scores your events, here in your browser.
          </Text>
          {demo}
        </>
      )}

      <Title order={2}>Ties</Title>
      <Text>
        Two percentiles are rarely equal, but it happens, for example when both archers shoot a
        perfect pass. The higher raw score then wins; if the scores are also equal, the archer whose
        arrow is closest to the middle wins, which the scorer decides by looking at the target.
      </Text>

      <Title order={2}>Updating handicaps</Title>
      <Text>
        The app can optionally adjust each archer&apos;s handicap as the event goes on. It blends
        the starting handicap with the handicap implied by the archer&apos;s most recent passes, so
        an archer who is clearly shooting better or worse than their number is judged against a more
        realistic spread. Only earlier passes are used, so correcting a score never changes the pass
        it came from.
      </Text>
    </>
  );
}
