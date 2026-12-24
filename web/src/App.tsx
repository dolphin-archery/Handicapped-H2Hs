import { Loader } from "@mantine/core";
import { lazy, Suspense } from "react";
import { HashRouter, Navigate, Route, Routes } from "react-router";
import { Shell } from "./components/Shell";
import { About } from "./routes/About";
import { Calculator } from "./routes/Calculator";
import {
  EventIndex,
  EventLayout,
  MatchRoute,
  PassRoute,
  ResultsRoute,
  SeriesRoute,
  SetupRoute,
  SingleMatchRoute,
} from "./routes/EventRoutes";
import { Home } from "./routes/Home";

// The maths page brings KaTeX with it, so it is its own chunk (decision D19).
const Maths = lazy(() => import("./routes/Maths").then((m) => ({ default: m.Maths })));

/**
 * The app's routes (UISpec.md 7.1), under a hash router (decision D2) so GitHub Pages never sees
 * a deep link. Unknown hashes go Home.
 *
 * @returns The router.
 */
export default function App() {
  return (
    <HashRouter>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Home />} />
          <Route path="calculator" element={<Calculator />} />
          <Route path="about" element={<About />} />
          <Route
            path="maths"
            element={
              <Suspense fallback={<Loader role="status" aria-label="Loading the page" />}>
                <Maths />
              </Suspense>
            }
          />
          <Route path="e/:id" element={<EventLayout />}>
            <Route index element={<EventIndex />} />
            <Route path="setup/:stage" element={<SetupRoute />} />
            <Route path="pass" element={<PassRoute />} />
            <Route path="pass/match/:i" element={<MatchRoute />} />
            <Route path="match" element={<SingleMatchRoute />} />
            <Route path="series" element={<SeriesRoute />} />
            <Route path="results" element={<Navigate to="leaderboard" replace />} />
            <Route path="results/:tab" element={<ResultsRoute />} />
            <Route path="*" element={<EventIndex />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </HashRouter>
  );
}
