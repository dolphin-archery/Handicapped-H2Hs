/**
 * The event routes (UISpec.md 7.1): the layout that loads the event in the URL (or shows "Event
 * not found"), the guard wrapper, and the views.
 */
import { Alert, Anchor, Button, Group, Loader, Stack, Text, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useEffect, type ReactNode } from "react";
import { Link, Navigate, Outlet, useNavigate, useParams } from "react-router";
import { useCurrentEvent } from "../app/currentEvent";
import { eventHomePath, guardEventView, type EventView, type ResultTab } from "../app/guards";
import { useServices } from "../app/services";
import { confirmDelete, downloadBackup } from "../components/eventActions";
import { usePageTitle } from "../components/usePageTitle";
import type { EventDocument, RoundRobinDocument, SingleMatchDocument } from "../engine/types";
import { Stage1 } from "../setup/Stage1";
import { Stage2 } from "../setup/Stage2";
import { Stage3 } from "../setup/Stage3";
import { ResultsView } from "../results/Results";
import { MatchStage1 } from "../match/MatchStage1";
import { MatchStage2 } from "../match/MatchStage2";
import { SingleMatchPage } from "../match/SingleMatchPage";
import { SeriesResultsPage } from "../match/SeriesResultsPage";
import { MatchPage } from "../scoring/MatchPage";
import { PassOverview } from "../scoring/PassOverview";

/**
 * Layout for `#/e/:id/...`: waits for the stored event, then shows the view; an unknown id gives
 * "Event not found" with a link Home; an unreadable stored value offers export, then delete.
 *
 * @returns The layout element.
 */
export function EventLayout() {
  const { state, routeId, remove } = useCurrentEvent();
  const { store } = useServices();
  const navigate = useNavigate();
  if (state.kind === "found" && state.id === routeId) return <Outlet />;
  if (state.kind === "missing" && state.id === routeId) return <EventNotFound />;
  if (state.kind === "corrupt" && state.id === routeId) {
    return (
      <Alert color="red" title="This saved event cannot be read">
        <Text size="sm">Download what can be read, then delete it.</Text>
        <Group mt="sm">
          <Button size="xs" variant="default" onClick={() => void downloadBackup(store, state.raw)}>
            Download what can be read
          </Button>
          <Button
            size="xs"
            color="red"
            onClick={() =>
              confirmDelete("this event", () => void remove().then(() => navigate("/")))
            }
          >
            Delete
          </Button>
        </Group>
      </Alert>
    );
  }
  if (state.kind === "failed" && state.id === routeId) {
    return (
      <Alert color="red" title="The event cannot be read">
        {state.message}
      </Alert>
    );
  }
  return <Loader role="status" aria-label="Loading the event" />;
}

/** "Event not found", with a link Home (UISpec.md 6, rule 5). */
function EventNotFound() {
  usePageTitle("Event not found");
  return (
    <Stack>
      <Title order={1}>Event not found</Title>
      <Text>There is no saved event at this address in this browser.</Text>
      <Anchor component={Link} to="/">
        Go to Home
      </Anchor>
    </Stack>
  );
}

/** Opens `#/e/:id` at the event's remembered or default view. */
export function EventIndex() {
  const { state } = useCurrentEvent();
  return state.kind === "found" ? <Navigate to={eventHomePath(state.doc)} replace /> : null;
}

/**
 * Show a view only if the stored event allows it; otherwise redirect with a short notification
 * (UISpec.md 6, rule 5).
 *
 * @param props.view - The view the route asks for.
 * @param props.children - The view.
 * @returns The view, or a redirect.
 */
function Guarded({ view, children }: { view: EventView; children: ReactNode }) {
  const { state } = useCurrentEvent();
  const verdict =
    state.kind === "found" ? guardEventView(state.doc, view) : { allowed: true as const };
  const message = verdict.allowed ? "" : verdict.message;
  useEffect(() => {
    if (message) notifications.show({ message });
  }, [message]);
  if (!verdict.allowed) return <Navigate to={verdict.redirect} replace />;
  return <>{children}</>;
}

/**
 * Render a view with the loaded event document (EventLayout shows the view only once it is found).
 *
 * @param props.children - Renders the view from the document.
 * @returns The view, or nothing while the event is not loaded.
 */
function WithDocument({ children }: { children: (doc: EventDocument) => ReactNode }) {
  const { state } = useCurrentEvent();
  return state.kind === "found" ? <>{children(state.doc)}</> : null;
}

/**
 * Render a view of one format only: the guard has already sent a document of the other format
 * elsewhere, so this shows nothing for it.
 *
 * @param props.children - Renders the view from the round robin document.
 * @returns The view, or nothing.
 */
function WithRoundRobin({ children }: { children: (doc: RoundRobinDocument) => ReactNode }) {
  return (
    <WithDocument>{(doc) => (doc.format === "single_match" ? null : children(doc))}</WithDocument>
  );
}

/**
 * The single match counterpart of `WithRoundRobin`.
 *
 * @param props.children - Renders the view from the single match document.
 * @returns The view, or nothing.
 */
function WithSingleMatch({ children }: { children: (doc: SingleMatchDocument) => ReactNode }) {
  return (
    <WithDocument>{(doc) => (doc.format === "single_match" ? children(doc) : null)}</WithDocument>
  );
}

/** `#/e/:id/setup/:stage`. */
export function SetupRoute() {
  const stage = Number(useParams().stage);
  if (stage !== 1 && stage !== 2 && stage !== 3) return <Navigate to=".." replace />;
  const View = { 1: Stage1, 2: Stage2, 3: Stage3 }[stage];
  const MatchView = { 1: MatchStage1, 2: MatchStage2, 3: null }[stage];
  return (
    <Guarded view={{ kind: "setup", stage }}>
      <WithDocument>
        {(doc) =>
          doc.format === "single_match" ? (
            MatchView !== null && <MatchView doc={doc} />
          ) : (
            <View doc={doc} />
          )
        }
      </WithDocument>
    </Guarded>
  );
}

/** `#/e/:id/pass`. */
export function PassRoute() {
  return (
    <Guarded view={{ kind: "pass" }}>
      <WithRoundRobin>{(doc) => <PassOverview doc={doc} />}</WithRoundRobin>
    </Guarded>
  );
}

/** `#/e/:id/pass/match/:i`. */
export function MatchRoute() {
  const index = useParams().i ?? "";
  return (
    <Guarded view={{ kind: "match", index }}>
      <WithRoundRobin>{(doc) => <MatchPage doc={doc} index={Number(index)} />}</WithRoundRobin>
    </Guarded>
  );
}

/** `#/e/:id/results/:tab`. */
export function ResultsRoute() {
  const tab = useParams().tab ?? "";
  return (
    <Guarded view={{ kind: "results", tab }}>
      <WithRoundRobin>{(doc) => <ResultsView doc={doc} tab={tab as ResultTab} />}</WithRoundRobin>
    </Guarded>
  );
}

/** `#/e/:id/match`: a single match event's scoring page. */
export function SingleMatchRoute() {
  return (
    <Guarded view={{ kind: "single" }}>
      <WithSingleMatch>{(doc) => <SingleMatchPage doc={doc} />}</WithSingleMatch>
    </Guarded>
  );
}

/** `#/e/:id/series`: a single match event's tally and every match. */
export function SeriesRoute() {
  return (
    <Guarded view={{ kind: "series" }}>
      <WithSingleMatch>{(doc) => <SeriesResultsPage doc={doc} />}</WithSingleMatch>
    </Guarded>
  );
}
