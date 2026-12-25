import { Box, useComputedColorScheme } from "@mantine/core";
import {
  Chart,
  Filler,
  Legend,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  type ChartDataset,
} from "chart.js";
import { useEffect, useRef } from "react";
import { SERIES_COLORS } from "../chart/chartSetup";

/** Axis text and grid colours per colour scheme (as the pair chart uses). */
const AXIS_COLORS = {
  light: { text: "#495057", grid: "rgba(0, 0, 0, 0.1)" },
  dark: { text: "#c9c9c9", grid: "rgba(255, 255, 255, 0.12)" },
} as const;

type Point = { x: number; y: number };

/** One curve of a static figure. */
export interface FigureSeries {
  /** The legend text. */
  label: string;
  /** "a" or "b": the first or second series colour. */
  color: "a" | "b";
  points: Point[];
  /** Points under the curve to shade (e.g. up to a score). */
  shaded?: Point[];
  /** A dashed vertical line at this x (e.g. the score shot). */
  marker?: number;
}

type FigureDataset = ChartDataset<"line", Point[]> & { hideInLegend?: boolean };

/**
 * A static figure's chart (UISpec.md 7.3, decision D20): smoothed curves in the two series colours,
 * optionally with the area up to a score shaded and a dashed marker at the score. Everything
 * plotted is passed in from the committed figure data; nothing is computed here. Drawn with
 * Chart.js and redrawn when the colour scheme changes; the canvas carries the accessible name.
 *
 * @param props.series - The curves.
 * @param props.xTitle - The x axis title.
 * @param props.label - The canvas's accessible name (a sentence saying what the figure shows).
 * @param props.xMin - Optional x axis minimum.
 * @param props.xMax - Optional x axis maximum.
 * @returns The chart.
 */
export function StaticChart({
  series,
  xTitle,
  label,
  xMin,
  xMax,
}: {
  series: FigureSeries[];
  xTitle: string;
  label: string;
  xMin?: number;
  xMax?: number;
}) {
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const scheme = useComputedColorScheme("light");

  useEffect(() => {
    if (canvas.current === null) return;
    Chart.register(LineController, LineElement, PointElement, LinearScale, Filler, Legend);
    const colors = SERIES_COLORS[scheme];
    const axis = AXIS_COLORS[scheme];
    const yMax = Math.max(...series.flatMap((s) => s.points.map((p) => p.y))) * 1.15;
    const datasets: FigureDataset[] = [];
    for (const s of series) {
      const color = colors[s.color];
      datasets.push({
        label: s.label,
        data: s.points,
        borderColor: color,
        backgroundColor: `${color}33`,
        fill: s.shaded === undefined,
        tension: 0.35,
        pointRadius: 0,
      });
      if (s.shaded !== undefined) {
        datasets.push({
          label: `${s.label}, shaded`,
          data: s.shaded,
          borderWidth: 0,
          backgroundColor: `${color}88`,
          fill: "origin",
          tension: 0.35,
          pointRadius: 0,
          hideInLegend: true,
        });
      }
      if (s.marker !== undefined) {
        datasets.push({
          label: `${s.label}, score shot`,
          data: [
            { x: s.marker, y: 0 },
            { x: s.marker, y: yMax },
          ],
          borderColor: color,
          borderWidth: 2,
          borderDash: [6, 4],
          pointRadius: 0,
          hideInLegend: true,
        });
      }
    }
    const scale = (title: string) => ({
      title: { display: true, text: title, color: axis.text },
      ticks: { color: axis.text },
      grid: { color: axis.grid },
    });
    // The curves' peaks, for the browser tests to see that a curve moved.
    canvas.current.dataset.peaks = JSON.stringify(
      series.map((s) => s.points.reduce((best, p) => (p.y > best.y ? p : best), s.points[0]).x),
    );
    const chart = new Chart(canvas.current, {
      type: "line",
      data: { datasets },
      options: {
        parsing: false,
        responsive: true,
        maintainAspectRatio: true,
        aspectRatio: 1.6,
        animation: false,
        events: [],
        plugins: {
          legend: {
            labels: {
              color: axis.text,
              filter: (item, data) =>
                !(data.datasets[item.datasetIndex ?? 0] as FigureDataset).hideInLegend,
            },
          },
        },
        scales: {
          x: { type: "linear", min: xMin, max: xMax, ...scale(xTitle) },
          y: { min: 0, max: yMax, ...scale("Probability") },
        },
      },
    });
    return () => chart.destroy();
  }, [series, xTitle, xMin, xMax, scheme]);

  return (
    <Box pos="relative" w="100%">
      <canvas ref={canvas} role="img" aria-label={label} />
    </Box>
  );
}
