# Handicapped H2Hs

A scoring tool for fair head-to-head (H2H) archery matches between archers of different skill levels and
bowstyles, using the Archery GB handicap system rather than a flat score allowance.

**Use it at https://dolphin-archery.github.io/Handicapped-H2Hs/** - nothing to install.

## How it works

Each archer's handicap gives a probability distribution of their score over a "pass" of a few arrows. A
pass is won by whichever archer did better relative to their own distribution (the higher percentile),
which allows for archers differing in how variable their scores are, not just in their average. Archers
rotate through opponents in a round robin, scoring a point per pass won. The full derivation is in
[`mathsExplained.md`](mathsExplained.md).

Everything runs in your browser: the app downloads its Python engine on the first visit (so it needs an
internet connection then), and events are saved only in that browser. Nothing is sent to a server. Use
**Download backup** to keep a copy of an event or move it to another device, and the CSV and PDF exports for
results.

## Repository structure

```
h2h/                  Python engine (runs in the browser via Pyodide)
  stats.py              handicap -> score distributions -> percentiles
  rotation.py           round-robin schedule, byes and sit-outs
  models.py             event model: targets, scoring, tie-breaks, passes
  outputs.py            leaderboard and per-archer results
  exports.py            CSV and PDF exports
  chart_data.py         data for the score distribution chart
  draw.py               the random pairing draw
  bridge.py             JSON command interface the web app calls
web/                  web app (React, Mantine, Vite, TypeScript)
  src/                  views, Pyodide worker, browser storage
  e2e/                  Playwright end-to-end tests
  tests/                Vitest unit tests
tests/                pytest suite, including golden bridge fixtures (tests/fixtures/bridge/)
Specification/        design documents, task lists and the development logbook
Initial Testing/      original problem write-up and evaluation of the statistical approach
scripts/              generator for THIRD_PARTY_NOTICES.md
.github/workflows/    CI (ci.yml) and GitHub Pages deployment (pages.yml)
```

## Development

Needs [`git`](https://git-scm.com/), [`uv`](https://docs.astral.sh/uv/) (Python 3.14) and
[Node.js](https://nodejs.org/) 24.

```bash
git clone https://github.com/dolphin-archery/Handicapped-H2Hs.git
cd Handicapped-H2Hs
uv sync                      # Python environment and dependencies
cd web && npm ci             # web dependencies
npm run dev                  # local dev server; open the address it prints
```

Tests:

```bash
uv run pytest                # Python engine (from the repository root)
cd web
npm run typecheck && npm run lint
npm test                     # Vitest
npm run e2e                  # Playwright: builds, then tests in Chromium, WebKit and a phone emulation
```

If an intended change to the engine alters its outputs, regenerate the golden fixtures with
`uv run python -m tests.bridge_fixtures`.

**CI and deployment:** every push and pull request runs the full test suite in GitHub Actions
(`.github/workflows/ci.yml`). Merging to `main` builds the site and deploys it to GitHub Pages
(`.github/workflows/pages.yml`).

**Design documents:** behaviour is specified in [`Specification/AISpec.md`](Specification/AISpec.md), the web
app in [`Specification/UISpec.md`](Specification/UISpec.md), and hosting constraints in
[`Specification/deploymentConstrains.md`](Specification/deploymentConstrains.md). Work is tracked as tasks in
`Specification/prd.json` and `Specification/UI-prd.json`, and recorded in
[`Specification/logbook.md`](Specification/logbook.md). Feedback on the app goes in
[`Specification/feedback.md`](Specification/feedback.md).

## Licence

Copyright (C) 2026 Alex Williams. Licensed under the GNU Affero General Public License,
version 3 only ([`LICENSE`](LICENSE)); the credit requirement and commercial-licensing
information are in [`NOTICE.md`](NOTICE.md).

In short: you may use, study, modify and share this software, including commercially, provided
that you keep the copyright notice and release your source under the same licence (including
for modified versions you run as a service). It comes **as is, without any warranty or
liability** (see sections 15 and 16 of the licence). If you want to use it under other terms, for
example in a closed-source or commercial product, ask about a separate commercial licence (see
`NOTICE.md`). Third-party libraries keep their own licences, listed in
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). That file is generated; regenerate it after
changing dependencies with `uv run python scripts/generate_third_party_notices.py` (run
`npm ci` in `web/` first).
