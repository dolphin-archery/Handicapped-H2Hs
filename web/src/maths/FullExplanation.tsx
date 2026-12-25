import { Anchor, List, Table, Text, Title } from "@mantine/core";
import type { ReactNode } from "react";
import data from "./figures.json";
import { SYMBOLS } from "./symbols";
import { Tex } from "./Tex";

const t = String.raw;

const setFigure = data.set;
const [lowSet, highSet] = setFigure.archers;
const teamFigure = data.teams;
const [memberA, memberB] = teamFigure.members;

/**
 * Inline equation.
 *
 * @param props.children - LaTeX source.
 * @returns The typeset equation.
 */
function I({ children }: { children: string }) {
  return <Tex>{children}</Tex>;
}

/**
 * Display equation on its own line.
 *
 * @param props.children - LaTeX source.
 * @returns The typeset equation.
 */
function D({ children }: { children: string }) {
  return <Tex block>{children}</Tex>;
}

/**
 * A small table that scrolls sideways on a narrow screen instead of widening the page.
 *
 * @param props.head - Column headings.
 * @param props.rows - Rows of cells.
 * @param props.caption - A short description for screen readers.
 * @returns The table.
 */
function Grid({
  head,
  rows,
  caption,
}: {
  head: ReactNode[];
  rows: ReactNode[][];
  caption: string;
}) {
  return (
    <Table.ScrollContainer
      minWidth={0}
      type="native"
      tabIndex={0}
      role="region"
      aria-label={caption}
    >
      <Table withTableBorder withColumnBorders fz="sm">
        <Table.Caption>{caption}</Table.Caption>
        <Table.Thead>
          <Table.Tr>
            {head.map((cell, i) => (
              <Table.Th key={i}>{cell}</Table.Th>
            ))}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row, i) => (
            <Table.Tr key={i}>
              {row.map((cell, j) => (
                <Table.Td key={j}>{cell}</Table.Td>
              ))}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

/**
 * The full explanation (UISpec.md 7.3): the derivation from a handicap to the winner of a pass,
 * built from `mathsExplained.md`, then the symbol table, limitations and references. It never
 * names functions, files or modules of the app or of the software that implements the scheme
 * (the software is only a reference-list entry).
 *
 * @returns The sections, to sit inside the page's collapsible panel.
 */
export function FullExplanation() {
  return (
    <>
      <Text>
        This is the whole calculation, step by step. It needs only school mathematics: squares,
        powers, percentages, probability and the exponential button on a calculator. Every symbol is
        explained where it first appears and again in the{" "}
        <Anchor
          component="button"
          type="button"
          onClick={() => document.getElementById("symbols")?.scrollIntoView({ block: "start" })}
        >
          table of symbols
        </Anchor>
        . Parts marked optional justify a result and can be skipped.
      </Text>

      <Title order={3}>1. The big picture</Title>
      <Text>The calculation is a chain of five steps:</Text>
      <List type="ordered" spacing={4}>
        <List.Item>
          a handicap <I>{t`h`}</I> fixes how widely an archer&apos;s arrows scatter (section 2);
        </List.Item>
        <List.Item>
          the scatter and the size of the target rings fix the chance of each score for one arrow
          (sections 3 to 5);
        </List.Item>
        <List.Item>
          adding up the arrows of a pass gives the chance of each pass total (section 6);
        </List.Item>
        <List.Item>
          the score actually shot is compared with the archer&apos;s own distribution, giving a
          percentile (section 7);
        </List.Item>
        <List.Item>the archer with the higher percentile wins the pass (section 7).</List.Item>
      </List>
      <Text>
        The key idea is that a handicap is not just an average score. It is a statement about
        accuracy, and accuracy fixes the whole distribution of scores, not only the average. We can
        then ask how impressive a pass was <em>for that archer</em>, which is a fairer question than
        who scored more.
      </Text>

      <Title order={3}>2. From handicap to group size</Title>
      <Text>
        Under the 2023 Archery GB handicap scheme (designed by Jack Atkinson, building on David
        Lane&apos;s original system), an archer of handicap <I>{t`h`}</I> shooting at distance{" "}
        <I>{t`d`}</I> metres has an angular spread (in radians, a unit of angle; a small angle of{" "}
        <I>{t`\theta`}</I> radians moves the arrow <I>{t`\theta`}</I> metres sideways for every
        metre of distance)
      </Text>
      <D>{t`\sigma_\theta(h,d) = 5\times10^{-4}\times 1.035^{\,h+6}\times e^{\,0.00365\,d}.`}</D>
      <Text>
        Multiplying by the distance turns the angle into a spread on the target, in metres:
      </Text>
      <D>{t`\boxed{\sigma_r(h,d) = d\times 5\times10^{-4}\times 1.035^{\,h+6}\times e^{\,0.00365\,d}}`}</D>
      <Text>
        We call <I>{t`\sigma_r`}</I> the group-size parameter. Section 3 says exactly what it means.
        Each piece of the formula does one job:
      </Text>
      <List spacing="xs">
        <List.Item>
          <I>{t`5\times10^{-4}`}</I> is the baseline angular error, half a milliradian, which sets
          the overall scale.
        </List.Item>
        <List.Item>
          <I>{t`1.035^{\,h+6}`}</I> makes each handicap point 3.5% worse. Handicap 40 is{" "}
          <I>{t`1.035^{10}\approx 1.41`}</I> times as spread out as handicap 30, and the group
          doubles every <I>{t`\ln 2/\ln 1.035\approx 20.1`}</I> handicap points. Over the whole
          scale of 0 to 150 the group grows by a factor of about 174.
        </List.Item>
        <List.Item>
          The &quot;+6&quot; only decides which handicap number counts as scratch (handicap 0). It
          is bookkeeping, not physics.
        </List.Item>
        <List.Item>
          Multiplying by <I>{t`d`}</I> reflects that the same wobble at the bow gives twice the miss
          at twice the range.
        </List.Item>
        <List.Item>
          <I>{t`e^{\,0.00365\,d}`}</I> is an excess-dispersion term: real archers do slightly worse
          at long range than pure geometry predicts. It is 1.07 at 18 m and 1.29 at 70 m.
        </List.Item>
      </List>
      <Text>
        <strong>Worked example.</strong> Handicap 30 at 18 m (WA 18 m indoor):
      </Text>
      <D>{t`\begin{aligned}\sigma_\theta &= 5\times10^{-4}\times 1.035^{36}\times e^{0.00365\times18}\\ &= 5\times10^{-4}\times 3.450\times 1.068 = 1.842\times10^{-3}\ \text{rad}\end{aligned}`}</D>
      <D>{t`\sigma_r = 18\times 1.842\times10^{-3} = 0.0332\ \text{m}\approx 3.3\ \text{cm}`}</D>
      <Grid
        caption="Group-size parameter at 18 m"
        head={["Handicap", <I key="s">{t`\sigma_r`}</I>]}
        rows={[
          ["10", "1.67 cm"],
          ["30", "3.32 cm"],
          ["50", "6.60 cm"],
        ]}
      />
      <Text size="sm">
        <strong>Where do the constants come from?</strong> The structure (a geometric scale in the
        handicap, an angle times a distance, plus an extra distance term) is Lane&apos;s modelling
        idea. The constants (3.5%, 0.5 milliradian, 0.00365, the offset 6) are design choices of the
        scheme, calibrated rather than derived from first principles; the sources do not give a
        derivation of the particular values. They are the part you trust when you use a handicap.
        The 2023 scheme replaced an older distance term and a 3.6% step, and extended the scale from
        0 to 100 up to 0 to 150.
      </Text>

      <Title order={3}>3. Where one arrow lands</Title>
      <Text>The model treats every shot as an independent random draw:</Text>
      <List type="ordered" spacing={4}>
        <List.Item>The archer aims at the centre of the gold.</List.Item>
        <List.Item>
          The horizontal miss <I>{t`x`}</I> and the vertical miss <I>{t`y`}</I> are independent, and
          each follows a normal (bell-curve) distribution centred on zero with the same spread{" "}
          <I>{t`\tau`}</I>.
        </List.Item>
      </List>
      <Text>
        Why a bell curve? A shot&apos;s error is the sum of many small independent wobbles (release,
        bow arm, sight, wind), and sums of many small independent effects tend to look bell-shaped
        (the central limit theorem). This is a modelling assumption, not something the handicap
        system proves. The bell curve with spread <I>{t`\tau`}</I> has density
      </Text>
      <D>{t`f(x) = \frac{1}{\tau\sqrt{2\pi}}\,e^{-x^2/(2\tau^2)},`}</D>
      <Text>
        so about 68% of shots land within <I>{t`\pm\tau`}</I> of the middle and about 95% within{" "}
        <I>{t`\pm2\tau`}</I>.
      </Text>
      <Text>
        Scoring only cares about the distance from the middle, <I>{t`r=\sqrt{x^2+y^2}`}</I>{" "}
        (Pythagoras). The chance that an arrow lands further out than a radius <I>{t`R`}</I> has a
        very clean form:
      </Text>
      <D>{t`\boxed{P(r>R) = \exp\!\left(-\frac{R^2}{\sigma_r^{2}}\right)},\qquad \sigma_r^{2}=2\tau^{2}.`}</D>
      <Text>
        Equivalently, <I>{t`r`}</I> follows a Rayleigh distribution, with density
      </Text>
      <D>{t`p(r) = \frac{2r}{\sigma_r^{2}}\,e^{-r^2/\sigma_r^{2}}.`}</D>
      <Text>
        Note that <I>{t`\sigma_r`}</I> is <em>not</em> the spread in one direction: it equals{" "}
        <I>{t`\sqrt2\,\tau`}</I>. As a check, at <I>{t`R=\sigma_r`}</I> the formula gives{" "}
        <I>{t`e^{-1}\approx37\%`}</I> of arrows outside, at <I>{t`R=2\sigma_r`}</I> about 1.8% (
        <I>{t`e^{-4}`}</I>) and at <I>{t`R=3\sigma_r`}</I> about 0.01% (<I>{t`e^{-9}`}</I>). So{" "}
        <I>{t`\sigma_r`}</I> is the radius that a bit under two thirds of arrows land inside, and
        almost nothing lands beyond three times that. A simulation of five million arrows with the
        per-direction spread <I>{t`\tau=\sigma_r/\sqrt2`}</I> reproduced the expected score of the
        formulas below to within simulation noise.
      </Text>
      <Text fw={700} size="sm">
        Why that formula (optional)
      </Text>
      <Text size="sm">
        Because <I>{t`x`}</I> and <I>{t`y`}</I> are independent, their joint density is the product
        of two bell curves, which depends only on <I>{t`r`}</I>:
      </Text>
      <D>{t`\frac{1}{2\pi\tau^2}\,e^{-x^2/(2\tau^2)}\,e^{-y^2/(2\tau^2)} = \frac{1}{2\pi\tau^2}\,e^{-r^2/(2\tau^2)}.`}</D>
      <Text size="sm">
        A thin ring of radius <I>{t`r`}</I> and width <I>{t`\mathrm{d}r`}</I> has area{" "}
        <I>{t`2\pi r\,\mathrm{d}r`}</I>, so the chance of landing in it is
      </Text>
      <D>{t`\frac{1}{2\pi\tau^2}\,e^{-r^2/(2\tau^2)}\times2\pi r\,\mathrm{d}r = \frac{r}{\tau^2}\,e^{-r^2/(2\tau^2)}\,\mathrm{d}r.`}</D>
      <Text size="sm">
        Substituting <I>{t`\sigma_r^2=2\tau^2`}</I> gives the Rayleigh density <I>{t`p(r)`}</I>.
        Adding up (integrating) from <I>{t`R`}</I> outwards: differentiating{" "}
        <I>{t`-e^{-r^2/\sigma_r^2}`}</I> gives exactly <I>{t`p(r)`}</I>, so the total is
      </Text>
      <D>{t`\left[-e^{-r^2/\sigma_r^2}\right]_R^\infty = e^{-R^2/\sigma_r^2}.`}</D>

      <Title order={3}>4. Rings, arrow thickness and scoring</Title>
      <Text>
        A target face is a set of concentric rings, each worth some points. On a standard 10-zone
        face of overall diameter <I>{t`D`}</I>, ring <I>{t`k`}</I> (counted from the middle,{" "}
        <I>{t`k=1,\dots,10`}</I>) has diameter <I>{t`\delta_k=kD/10`}</I> and is worth{" "}
        <I>{t`11-k`}</I> points. For the 40 cm WA 18 m face the ring diameters are 4, 8, 12, ... 40
        cm. Compound archers shoot the same face indoors with a smaller inner ten (2 cm across):
        only arrows inside it score 10, and the band out to the 8 cm ring scores 9. Other faces
        (5-zone, 11-zone, triple spots and so on) work in the same way with their own ring diameters
        and points; nothing below assumes ten zones. The most one arrow can score is the top
        ring&apos;s value, so the most a pass of <I>{t`n`}</I> arrows can score is <I>{t`n`}</I>{" "}
        times that (120 for 12 arrows on a 10-zone face).
      </Text>
      <Text>
        An arrow scores the higher ring if it touches the line, so its centre only has to land
        within the ring&apos;s radius plus the arrow&apos;s own radius <I>{t`a`}</I>. The 2023
        scheme uses an arrow diameter of 9.3 mm indoors (so <I>{t`a=4.65`}</I> mm) and 5.5 mm
        outdoors (<I>{t`a=2.75`}</I> mm). Whether a target counts as indoor comes from the round or,
        for a custom target, from its distance (25 m or less is indoor). The effective scoring
        radius of ring <I>{t`k`}</I> is
      </Text>
      <D>{t`R_k = a + \frac{\delta_k}{2}.`}</D>
      <Text>
        An arrow scores worse than ring <I>{t`k`}</I> exactly when its centre is further out than{" "}
        <I>{t`R_k`}</I>. By section 3 that has probability
      </Text>
      <D>{t`q_k = P(r>R_k) = \exp\!\left(-\left(\frac{a+\delta_k/2}{\sigma_r}\right)^{2}\right).`}</D>
      <Text>This tail probability is the building block of everything that follows.</Text>

      <Title order={3}>5. The score of one arrow</Title>
      <Text>
        Number the rings from the inside out, <I>{t`k=1,\dots,K`}</I>, with points{" "}
        <I>{t`s_1>s_2>\dots>s_K`}</I>, and set <I>{t`q_0=1`}</I>. An arrow scores <I>{t`s_k`}</I> if
        it landed beyond ring <I>{t`k-1`}</I> (probability <I>{t`q_{k-1}`}</I>) but not beyond ring{" "}
        <I>{t`k`}</I>. Landing beyond ring <I>{t`k`}</I> is a part of landing beyond ring{" "}
        <I>{t`k-1`}</I>, so the chance of the band between them is a subtraction:
      </Text>
      <D>{t`\boxed{P(S=s_k) = q_{k-1}-q_k,\qquad P(S=0)=q_K}`}</D>
      <Text>
        The second case is a miss: further out than the outermost ring. By construction the
        probabilities add up to exactly 1.
      </Text>
      <Text>
        <strong>Worked example.</strong> Handicap 30 at 18 m: <I>{t`\sigma_r=3.316`}</I> cm and{" "}
        <I>{t`a=0.465`}</I> cm.
      </Text>
      <Grid
        caption="One-arrow scores for handicap 30 at 18 m"
        head={[
          "Ring (points)",
          <I key="r">{t`R_k`}</I>,
          <I key="u">{t`R_k/\sigma_r`}</I>,
          <I key="q">{t`q_k=e^{-(R_k/\sigma_r)^2}`}</I>,
          <I key="p">{t`P(S=s_k)=q_{k-1}-q_k`}</I>,
        ]}
        rows={[
          ["10", "2 + 0.465 = 2.465 cm", "0.743", "0.5754", "1 - 0.5754 = 0.4246"],
          ["9", "4 + 0.465 = 4.465 cm", "1.347", "0.1632", "0.5754 - 0.1632 = 0.4122"],
          ["8", "6 + 0.465 = 6.465 cm", "1.950", "0.0224", "0.1632 - 0.0224 = 0.1408"],
          ["7", "8 + 0.465 = 8.465 cm", "2.553", "0.0015", "0.0224 - 0.0015 = 0.0209"],
          ["6", "10 + 0.465 = 10.465 cm", "3.156", "0.00005", "0.0014"],
          ["5 or less", "", "", "", "about 0.00005 in total"],
        ]}
      />
      <Text>
        So a handicap 30 archer shoots about 42% tens, 41% nines, 14% eights, 2% sevens and almost
        nothing lower. The distribution also changes <em>shape</em> with handicap, not just
        position:
      </Text>
      <Grid
        caption="One-arrow score probabilities at 18 m for three handicaps"
        head={["Handicap", "10", "9", "8", "7", "6", "5", "4 or less", "Mean per arrow"]}
        rows={[
          ["10", "0.888", "0.111", "0.001", "0", "0", "0", "0", "9.887"],
          ["30", "0.425", "0.412", "0.141", "0.021", "0.001", "0", "0", "9.237"],
          ["50", "0.130", "0.237", "0.250", "0.190", "0.112", "0.053", "0.028", "7.802"],
        ]}
      />
      <Text>
        At handicap 10 almost every arrow is a 10 or a 9; at handicap 50 the arrows spread over six
        or seven scores. That is the information a flat score allowance throws away.
      </Text>
      <Text>
        The mean score of one arrow is <I>{t`\mu=\sum_k s_k\,P(S=s_k)`}</I>. Rearranging (each ring
        boundary crossed on the way out costs the difference in points between the two rings) gives
        a shortcut:
      </Text>
      <D>{t`\mu = s_1 - \sum_{k=1}^{K}\Delta_k\,q_k,\qquad \Delta_k = s_k-s_{k+1}\ (k<K),\quad \Delta_K=s_K.`}</D>
      <Text>
        On a 10-zone face every <I>{t`\Delta_k=1`}</I>, so <I>{t`\mu=10-\sum_{k=1}^{10}q_k`}</I>.
        Check for handicap 30:{" "}
        <I>{t`\mu = 10(0.4246)+9(0.4122)+8(0.1408)+7(0.0209)+6(0.0014)=9.237`}</I>. The published
        handicap tables are just this mean multiplied by the arrows in the round; this app keeps the
        whole distribution instead of discarding everything but the mean.
      </Text>

      <Title order={3}>6. The score of a whole pass</Title>
      <Text>
        A pass is <I>{t`n`}</I> arrows (12 by default). If the arrows are independent and identical,
        the pass total comes from combining the one-arrow distribution with itself. For two arrows,
        the total is <I>{t`t`}</I> if the first scores <I>{t`s`}</I> and the second <I>{t`t-s`}</I>.
        Independent chances multiply, and we add over all ways of reaching the same total:
      </Text>
      <D>{t`P(T_2=t)=\sum_{s}P(S=s)\,P(S=t-s).`}</D>
      <Text>
        This operation is called a convolution. A toy example with the rounded handicap 30 values
        10: 0.42, 9: 0.41, 8: 0.14, 7: 0.03:
      </Text>
      <Grid
        caption="Two-arrow totals"
        head={["Total", "Ways to make it", "Probability"]}
        rows={[
          ["20", "10+10", <I key="1">{t`0.42^2=0.1764`}</I>],
          ["19", "10+9, 9+10", <I key="2">{t`2\times0.42\times0.41=0.3444`}</I>],
          ["18", "10+8, 8+10, 9+9", <I key="3">{t`2\times0.42\times0.14+0.41^2=0.2857`}</I>],
          [
            "17",
            "10+7, 7+10, 9+8, 8+9",
            <I key="4">{t`2\times0.42\times0.03+2\times0.41\times0.14=0.1400`}</I>,
          ],
          ["16", "9+7, 7+9, 8+8", <I key="5">{t`2\times0.41\times0.03+0.14^2=0.0442`}</I>],
          ["15", "8+7, 7+8", <I key="6">{t`2\times0.14\times0.03=0.0084`}</I>],
          ["14", "7+7", <I key="7">{t`0.03^2=0.0009`}</I>],
        ]}
      />
      <Text>The probabilities add up to 1.0000, as they must.</Text>
      <Text>
        For three arrows, combine the two-arrow distribution with the one-arrow one in the same way,
        and so on <I>{t`n-1`}</I> times. The result is exact: no simulation and no bell-curve
        approximation. That matters, because a pass distribution is not a symmetric bell curve for a
        good archer: totals are capped at <I>{t`n`}</I> times the top ring, so the distribution is
        squashed against that ceiling and skewed to the left. For handicap 30 over 12 arrows the
        maximum possible 120 has a probability of only about 0.003%, yet the mean is 110.85.
      </Text>
      <Text>For independent arrows, two shortcuts hold:</Text>
      <D>{t`\mu_n = n\,\mu,\qquad \sigma_n=\sqrt{n}\,\sigma_1.`}</D>
      <Text>
        The first says the mean of a pass is <I>{t`n`}</I> times the mean of one arrow (12 × 9.237 =
        110.85). The second says the variance adds up, so the standard deviation grows like{" "}
        <I>{t`\sqrt n`}</I> (here <I>{t`0.778\times\sqrt{12}=2.70`}</I>). A handicap 30 pass is
        typically 110.85 plus or minus 2.7; a handicap 50 pass averages 93.6 with a spread of 5.3.
        The worse archer is both lower and about twice as variable.
      </Text>

      <Title order={3}>7. Deciding who wins a pass</Title>
      <Text>
        <strong>Why not compare raw scores?</strong> If A (handicap 30, mean 110.85) and B (handicap
        50, mean 93.6) simply compare totals, A wins more than 99.8% of the time. A flat allowance
        would fix the average gap but not the different variability: B&apos;s spread is twice as
        wide, so B&apos;s good days are far more extreme in absolute terms, while A&apos;s range is
        squeezed against the ceiling.
      </Text>
      <Text>
        <strong>The percentile method.</strong> For each archer, use their own pass distribution{" "}
        <I>{t`F`}</I> (section 6) and compute the percentile of the score <I>{t`x`}</I> they
        actually shot:
      </Text>
      <D>{t`\mathrm{pct}(x) = P(T_n\le x)=\sum_{t\le x}P(T_n=t).`}</D>
      <Text>
        This answers: what fraction of the time would an archer of this handicap shoot this score or
        worse? The archer with the higher percentile, who over-performed their own handicap by more,
        wins the pass.
      </Text>
      <Grid
        caption="Worked example: A is handicap 30, B is handicap 50, 12 arrows at 18 m"
        head={[
          "A shoots",
          "B shoots",
          "A's percentile",
          "B's percentile",
          "Winner",
          "Winner on raw score",
        ]}
        rows={[
          ["108", "95", "0.189", "0.626", "B", "A"],
          ["108", "90", "0.189", "0.273", "B", "A"],
          ["110", "100", "0.434", "0.905", "B", "A"],
          ["105", "100", "0.029", "0.905", "B", "A"],
        ]}
      />
      <Text>
        In the first row A&apos;s 108 is below A&apos;s own average of 110.85 (only 19% of A&apos;s
        passes are that bad or worse), while B&apos;s 95 is a little above B&apos;s average of 93.6,
        so B had the better day relative to their handicap.
      </Text>
      <Text>
        <strong>Why this is fair.</strong> If every archer shoots exactly as their handicap
        predicts, their percentile is spread evenly between 0 and 1 (for a continuous measurement),
        whatever the handicap. Two such archers therefore each have a 50% chance of the higher
        percentile, however different their handicaps. Because pass scores are whole numbers the
        percentile is only approximately even, which is why a tie-break is still needed.
      </Text>
      <Text>
        <strong>Ties.</strong> If the two percentiles are equal, the higher raw score wins; if that
        is also equal, the archers inspect the target and the one whose arrow is closest to the
        middle wins, which the scorer records. There is no random element, so a pass between two
        archers always has a winner. Ties do arise: a perfect score has percentile exactly 1 for any
        archer, and two perfect passes are a genuine tie.
      </Text>
      <Text>
        <strong>Over a whole event.</strong> Every archer shoots one pass against each opponent in
        turn (a round robin, built with the circle method; an odd number of archers gives one bye
        per rotation, in which the archer shoots alone with no comparison). The leaderboard gives 1
        point for each pass won and none for a pass lost; every pass has a winner, so no points are
        shared. Which archer meets whom in which pass is a random draw made before the event starts.
        Each archer&apos;s distribution depends only on their own handicap and target, never on the
        opponent.
      </Text>

      <Title order={3}>8. Updating handicaps during an event</Title>
      <Text>
        In advanced setup the scorer can choose to update each archer&apos;s handicap as the event
        goes on, so that an archer shooting much better or worse than their stated handicap is
        judged against a more realistic distribution later. Two whole-number settings control it:
        the look-back <I>{t`L`}</I> (default 4), the number of the archer&apos;s most recent passes
        used, and the start weight <I>{t`w`}</I> (default: the number of passes each archer shoots),
        how many passes&apos; worth the starting handicap <I>{t`H_0`}</I> counts for.
      </Text>
      <Text>
        Before an archer&apos;s pass, let <I>{t`j`}</I> be the number of passes they have already
        shot and <I>{t`m=\min(L,j)`}</I>. If <I>{t`m=0`}</I> the handicap is <I>{t`H_0`}</I>.
        Otherwise let <I>{t`H_r`}</I> be the handicap implied by the total of their last{" "}
        <I>{t`m`}</I> pass scores, over those <I>{t`mn`}</I> arrows on their own target (the
        equivalent handicap of section 9; a total of 0 has none and counts as 150). The handicap
        used for the pass is the weighted average
      </Text>
      <D>{t`H = \frac{w\,H_0 + m\,H_r}{w+m},`}</D>
      <Text>
        kept within 0 to 150. This <I>{t`H`}</I> then replaces <I>{t`h`}</I> in sections 2 to 7 for
        that pass: it sets the archer&apos;s distribution, and so their percentile and the winner.
        Only passes before the current one are used, so correcting the current pass&apos;s scores
        never changes it. For example, with <I>{t`H_0=40`}</I>, <I>{t`w=5`}</I>, <I>{t`L=4`}</I> and
        four earlier passes whose combined score implies <I>{t`H_r=32`}</I>:
      </Text>
      <D>{t`H=\frac{5\times40+4\times32}{5+4}=36.4.`}</D>

      <Title order={3}>9. Going backwards: score to handicap</Title>
      <Text>
        The app also shows an equivalent handicap beside each pass score, each archer&apos;s
        handicap to date, and the handicap calculator turns a full-round score into a handicap. This
        reverses section 5: the expected score of a round, <I>{t`E(h)`}</I> (the mean of section 5
        times the arrows at each distance, summed over the round), falls steadily as <I>{t`h`}</I>{" "}
        rises, so for a target score <I>{t`G`}</I> we look for the handicap with <I>{t`E(h)=G`}</I>.
        This is solved numerically by root-finding (Brent&apos;s method, a robust version of
        &quot;guess, check, narrow down the interval&quot;): the expected score is evaluated at
        trial handicaps until it matches <I>{t`G`}</I>. The official tables use whole-number
        handicaps and round the expected score up, and the calculator follows that convention when
        whole numbers are wanted.
      </Text>
      <Text>
        <strong>Caveat.</strong> For a single 12-arrow pass the equivalent handicap is very noisy:
        the pass is one random draw (a spread of 2.7 points even at handicap 30), whereas a handicap
        is defined from the average of whole rounds. With constant handicaps it is shown for
        interest only and plays no part in deciding winners, which goes from handicap to
        distribution to percentile and never the other way round. With updating on (section 8), the
        equivalent handicap of several recent passes feeds into the <em>next</em> pass&apos;s
        handicap, averaged with the starting handicap to damp the noise; it never changes the result
        of the pass it came from.
      </Text>

      <Title order={3}>10. Single matches</Title>
      <Text>
        A single match is between two competitors, each with their own handicap and target, so each
        has their own distributions; neither depends on the opponent. Let <I>{t`n_e`}</I> be the
        number of arrows in one set or end (3 by default). The score of a set is the total of{" "}
        <I>{t`n_e`}</I> arrows, whose distribution <I>{t`F`}</I> is that of section 6 with{" "}
        <I>{t`n=n_e`}</I>. A cumulative match of <I>{t`M`}</I> ends has the total of{" "}
        <I>{t`Mn_e`}</I> arrows, section 6 with <I>{t`n=Mn_e`}</I>; a shoot-off is a single arrow,
        section 5.
      </Text>
      <Text>
        <strong>Set system.</strong> In a set, competitor A shoots <I>{t`x_A`}</I> and B shoots{" "}
        <I>{t`x_B`}</I>. Each score becomes a percentile in its own competitor&apos;s set
        distribution, as in section 7:
      </Text>
      <D>{t`\mathrm{pct}(x_A)=P(T_{n_e}\le x_A)\ \text{using A's own handicap; likewise for B.}`}</D>
      <Text>
        The higher percentile wins the set and earns 2 set points. If the percentiles are equal, the
        higher set score wins; if the scores are equal too, the set is drawn and each earns 1 set
        point. Every set therefore hands out exactly 2 set points. Writing <I>{t`W_A`}</I> and{" "}
        <I>{t`W_B`}</I> for the set points so far, the first competitor to reach <I>{t`N`}</I> set
        points (6 by default) wins the match; if both reach <I>{t`N-1`}</I> (5-5 with 6 to win), a
        shoot-off decides it.
      </Text>
      <Grid
        caption={`Worked example: A is handicap ${lowSet.handicap}, B is handicap ${highSet.handicap}, ${setFigure.arrows}-arrow sets at ${data.round}`}
        head={["", "Set score", "Average set", "Percentile", "Set points"]}
        rows={[
          [
            "A",
            String(lowSet.score),
            lowSet.mean_text,
            lowSet.percentile_text,
            setFigure.winner === 0 ? "2" : "0",
          ],
          [
            "B",
            String(highSet.score),
            highSet.mean_text,
            highSet.percentile_text,
            setFigure.winner === 1 ? "2" : "0",
          ],
        ]}
      />
      <Text>
        B wins the set with the lower raw score: {highSet.score} is a good set for a handicap{" "}
        {highSet.handicap} archer, averaging {highSet.mean_text}, whereas {lowSet.score} is only an
        ordinary one for a handicap {lowSet.handicap} archer, averaging {lowSet.mean_text}.
      </Text>
      <Text>
        <strong>Cumulative system.</strong> After each end the running total is shown with its
        percentile in the distribution of the arrows shot so far, for information only. After the
        last end each competitor&apos;s total is turned into a percentile in the distribution of all{" "}
        <I>{t`Mn_e`}</I> arrows, and the higher percentile wins. If the percentiles are equal the
        higher total wins, and if the totals are equal too a shoot-off decides the match.
      </Text>
      <Text>
        <strong>Shoot-off.</strong> Each competitor shoots one arrow, and the percentile of its
        score in their one-arrow distribution <I>{t`P(S\le s)`}</I> decides: the higher percentile,
        then the higher score, then the arrow closest to the middle, recorded by the scorer as in
        section 7. A shoot-off therefore always has a winner, and its arrows belong to no set, end
        or match handicap.
      </Text>
      <Text>
        <strong>Match handicap and rematches.</strong> For individuals, the match handicap is the
        equivalent handicap (section 9) of the total of all the set or end arrows the competitor
        shot in the match, on their own target, to one decimal place; it is not shown for a total of
        0, which counts as 150 in a rematch. A rematch can keep the handicaps of the match just
        finished or use each archer&apos;s match handicap. Unlike the moving average of section 8 it
        uses the match before only, with no weight on the starting handicap.
      </Text>

      <Title order={3}>11. Teams</Title>
      <Text>
        In a team event the competitors are teams of <I>{t`c`}</I> members (2 to 6). Each member has
        their own handicap and target, and in a pass every member shoots <I>{t`n`}</I> arrows, so
        the team shoots <I>{t`cn`}</I> arrows. Let <I>{t`X_i`}</I> be the total of member{" "}
        <I>{t`i`}</I>&apos;s <I>{t`n`}</I> arrows: its distribution is the pass distribution{" "}
        <I>{t`F`}</I> of section 6 for that member&apos;s handicap and target, so members on
        different targets are no problem. The team&apos;s score for the pass is
      </Text>
      <D>{t`Y=X_1+X_2+\dots+X_c.`}</D>
      <Text>
        Arrows are independent, so the members&apos; totals are independent too, and the
        distribution of a sum of independent whole-number scores is a convolution, exactly as for
        adding arrows in section 6. For two members,
      </Text>
      <D>{t`P(Y=t)=\sum_{u}P(X_1=u)\,P(X_2=t-u),`}</D>
      <Text>
        and for more members the result is convolved with the next member&apos;s distribution in
        turn. Means and variances of independent totals add:
      </Text>
      <D>{t`\mu_Y=\sum_{i=1}^{c}\mu_{X_i},\qquad \sigma_Y^2=\sum_{i=1}^{c}\sigma_{X_i}^2.`}</D>
      <Text>
        So the team&apos;s spread is centred on the sum of the members&apos; averages and is wider
        than any one member&apos;s, but relatively narrower (its standard deviation grows like the
        square root of the number of arrows, not in proportion to it). The team is then treated as a
        single archer in sections 7 and 10: its total is turned into the percentile{" "}
        <I>{t`P(Y\le t)`}</I> in its own distribution, the higher percentile wins, and ties go to
        the higher total and then to the arrow closest to the middle. For the page&apos;s example,
        two members of handicap {memberA.handicap} and {memberB.handicap} with {teamFigure.arrows}{" "}
        arrows each at {data.round} average {memberA.mean_text} and {memberB.mean_text}, so the team
        averages {teamFigure.team.mean_text} with a standard deviation of {teamFigure.team.std_text}
        ; a team total of {teamFigure.team.score} has percentile {teamFigure.team.percentile_text}.
      </Text>
      <Text>
        <strong>Team events and matches.</strong> The team&apos;s pass is <I>{t`cn`}</I> arrows, so{" "}
        <I>{t`cn`}</I> must divide the arrows the team shoots in the event. In a single match the
        set or end total is the sum of the members&apos; arrows in the set or end, the cumulative
        total the sum over the whole match, and a shoot-off is one arrow from each member (a total
        of <I>{t`c`}</I> arrows); each is compared through the team&apos;s own distribution as in
        section 10. Because a team total does not give any member&apos;s own score, a team has no
        equivalent handicap, no match handicap and no handicap updating.
      </Text>

      <Title order={3} id="symbols">
        12. Table of symbols
      </Title>
      <div data-testid="symbol-table">
        <Grid
          caption="Symbols used in this explanation"
          head={["Symbol", "Meaning"]}
          rows={SYMBOLS.map(([tex, meaning]) => [<Tex key={tex}>{tex}</Tex>, meaning])}
        />
      </div>

      <Title order={3}>13. Limitations</Title>
      <Text>Being explicit about these is part of using the system honestly.</Text>
      <List type="ordered" spacing="xs">
        <List.Item>
          <strong>One number sets everything.</strong> Both the mean and the spread come from a
          single <I>{t`\sigma_r`}</I>, so the model cannot represent two archers with the same
          average but different consistency. In particular it has no bowstyle term: a longbow and a
          recurve archer of the same handicap are modelled as equally consistent.
        </List.Item>
        <List.Item>
          <strong>Circular bell-curve aiming error centred on the gold.</strong> Real groups can be
          off-centre (a sight set slightly wrong), taller than wide (arrow drop, fatigue) or have
          the occasional wild arrow that a bell curve underestimates.
        </List.Item>
        <List.Item>
          <strong>Arrows are independent and identical.</strong> There is no warming up, fatigue,
          momentum or &quot;bad end&quot;. This is what allows the convolution and the{" "}
          <I>{t`\sqrt n`}</I> scaling.
        </List.Item>
        <List.Item>
          <strong>The handicap is treated as exactly known.</strong> A handicap from one lucky round
          is treated like one from fifty. By default it is constant through the event; the optional
          update of section 8 lets it follow an archer&apos;s form, but by a simple weighted average
          from short, noisy samples, not a statistical model of changing ability.
        </List.Item>
        <List.Item>
          <strong>The constants are calibrated, not derived</strong> (section 2).
        </List.Item>
        <List.Item>
          <strong>Percentile comparison is only approximately fair for whole-number scores</strong>{" "}
          (section 7), and perfect or near-ceiling passes tie, which is resolved by the raw score
          and then by whose arrow is closest to the middle.
        </List.Item>
        <List.Item>
          <strong>Scoring faces use whole-number ring scores</strong> with no separate count of
          inner tens. The most one arrow can score is read from each archer&apos;s own face, and
          score entry is limited to <I>{t`n`}</I> times that.
        </List.Item>
        <List.Item>
          <strong>A team is judged only by its total.</strong> The model adds the members&apos;
          arrows as independent, so a strong member can cover a weak one, nothing is learned about
          the individual members from a team score, and handicaps are not updated in a team event.
        </List.Item>
      </List>

      <Title order={3}>14. References</Title>
      <List type="ordered" spacing="xs">
        <List.Item>
          Lane, D. (2013).{" "}
          <em>The Construction of the Graduated Handicap Tables for Target Archery.</em>{" "}
          <Anchor
            href="https://www.jackatkinson.net/files/Handicap_Tables_2013.pdf"
            target="_blank"
            rel="noreferrer"
          >
            jackatkinson.net/files/Handicap_Tables_2013.pdf
          </Anchor>
          . The original derivation of the tables (known here only through the later sources).
        </List.Item>
        <List.Item>
          Atkinson, J. (2024, 2 December). <em>Handicap System Maths.</em> Archery Geekery.{" "}
          <Anchor
            href="https://archerygeekery.co.uk/2024/12/02/handicap-system-maths/"
            target="_blank"
            rel="noreferrer"
          >
            archerygeekery.co.uk/2024/12/02/handicap-system-maths/
          </Anchor>
          . The equations for the angular spread, the group size, the Rayleigh density and the
          expected score, and the comparison of the old and new schemes.
        </List.Item>
        <List.Item>
          Atkinson, J. <em>archeryutils</em> (Python package), the software that implements the
          Archery GB handicap scheme used by this app.{" "}
          <Anchor
            href="https://github.com/jatkinson1000/archeryutils"
            target="_blank"
            rel="noreferrer"
          >
            github.com/jatkinson1000/archeryutils
          </Anchor>
          .
        </List.Item>
        <List.Item>
          Park, J. (2014).{" "}
          <em>
            Modelling archers&apos; scores at different distances to quantify score loss due to
            equipment selection and technique errors.
          </em>{" "}
          <Anchor href="https://doi.org/10.1177/1754337114539308" target="_blank" rel="noreferrer">
            doi.org/10.1177/1754337114539308
          </Anchor>
          .{" "}
          <em>
            Proceedings of the Institution of Mechanical Engineers, Part P: Journal of Sports
            Engineering and Technology
          </em>
          . Cited by the handicap software; not consulted directly.
        </List.Item>
      </List>
    </>
  );
}
