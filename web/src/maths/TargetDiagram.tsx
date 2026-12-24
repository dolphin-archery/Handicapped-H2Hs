import { SERIES_COLORS } from "../chart/chartSetup";

/** Ring fills from the centre out (alternating pale greys read in both colour schemes). */
const RING_FILLS = ["#f1f3f5", "#dee2e6"];

/**
 * A hand-drawn target face with arrows scattered around the gold (UISpec.md 7.3, decision D20):
 * the rings are circles at the face's ring diameters and each dot is an arrow's centre, at the
 * positions of the committed figure data (centimetres from the middle).
 *
 * @param props.rings - Ring diameters in cm, smallest first.
 * @param props.arrowRadius - The arrow's radius in cm (the dot size).
 * @param props.arrows - Arrow positions `[x, y]` in cm from the middle.
 * @param props.color - "a" or "b": which series colour the dots take.
 * @param props.label - The diagram's accessible name.
 * @returns The SVG.
 */
export function TargetDiagram({
  rings,
  arrowRadius,
  arrows,
  color,
  label,
}: {
  rings: number[];
  arrowRadius: number;
  arrows: number[][];
  color: "a" | "b";
  label: string;
}) {
  const outer = rings[rings.length - 1] / 2;
  const pad = 0.5;
  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`${-outer - pad} ${-outer - pad} ${2 * (outer + pad)} ${2 * (outer + pad)}`}
      style={{ width: "100%", height: "auto", maxWidth: 260, display: "block", margin: "0 auto" }}
    >
      {[...rings].reverse().map((diameter, i) => (
        <circle
          key={diameter}
          r={diameter / 2}
          fill={RING_FILLS[(rings.length - 1 - i) % 2]}
          stroke="#868e96"
          strokeWidth={0.2}
        />
      ))}
      {arrows.map(([x, y], i) => (
        <circle
          key={i}
          cx={x}
          cy={y}
          r={Math.max(arrowRadius, 0.5)}
          fill={SERIES_COLORS.light[color]}
          stroke="#ffffff"
          strokeWidth={0.2}
        />
      ))}
    </svg>
  );
}
