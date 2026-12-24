/**
 * Small helpers for team events (Feedback 11, AISpec.md 5.11): which kind of competitors an event
 * has, and how a team's rows map to and from the document.
 */
import type {
  CompetitorKind,
  DocumentArcher,
  DocumentTeam,
  EventDocument,
  Stage2Row,
  TeamRow,
} from "../engine/types";

/**
 * Whether an event's competitors are teams.
 *
 * @param doc - The event document (a document saved before Feedback 11 has no `competitors`).
 * @returns True for a team event.
 */
export function isTeamEvent(doc: { setup: { competitors?: CompetitorKind } }): boolean {
  return doc.setup.competitors === "team";
}

/**
 * One member's Stage 2 row, from the document's archer entry.
 *
 * @param archer - The stored archer entry.
 * @returns The row, in the form's shape (target fields only for advanced setup).
 */
export function memberRow(archer: DocumentArcher): Stage2Row {
  return {
    name: archer.name,
    bowstyle: archer.bowstyle,
    handicap: archer.handicap,
    ...(archer.target === null
      ? {}
      : {
          distance: archer.target.distance_key,
          face_cm: archer.target.face_cm,
          face_type: archer.target.face_type,
        }),
  };
}

/**
 * The teams of a document as Stage 2 rows.
 *
 * @param teams - The stored teams (undefined for an individual event).
 * @returns One row per team, members in order.
 */
export function teamRowsFromDocument(teams: DocumentTeam[] | undefined): TeamRow[] {
  return (teams ?? []).map((team) => ({ name: team.name, members: team.members.map(memberRow) }));
}

/**
 * Shape team rows to the counts Stage 1 chose: padded with empty rows, or cut, so a changed team
 * size or number of teams keeps whatever was typed in the places that remain.
 *
 * @param teams - The rows typed or stored.
 * @param count - Number of teams.
 * @param size - Members per team.
 * @returns Exactly `count` teams of `size` members.
 */
export function fitTeams(teams: TeamRow[], count: number, size: number): TeamRow[] {
  const empty: Stage2Row = { name: "", bowstyle: "", handicap: "" };
  return Array.from({ length: count }, (_, i) => {
    const team = teams[i] ?? { name: "", members: [] };
    return {
      name: team.name,
      members: Array.from({ length: size }, (_, m) => team.members[m] ?? empty),
    };
  });
}

/**
 * The word for a competitor in an event.
 *
 * @param doc - The event document.
 * @returns "Team" or "Archer".
 */
export function competitorWord(doc: EventDocument): "Team" | "Archer" {
  return isTeamEvent(doc) ? "Team" : "Archer";
}
