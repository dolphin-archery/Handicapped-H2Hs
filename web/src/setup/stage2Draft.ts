import { teamRowsFromDocument } from "../app/teams";
import type { RoundRobinDocument, Stage2Row, TeamRow, UpdatingForm } from "../engine/types";

/** Stage 2's draft: the archer rows and the updating parameters, as typed. */
export interface Stage2Draft {
  rows: Stage2Row[];
  updating: UpdatingForm;
  /** A team event's rows (Feedback 11); `rows` is then empty. */
  teams?: TeamRow[];
}

/**
 * Stage 2's values as stored in the document, in the form's shape (to start the form, or to keep
 * the archers as a draft when a changed Stage 1 clears them).
 *
 * @param doc - The event document.
 * @returns The rows (entry order) and the updating parameters.
 */
export function stage2FromDocument(doc: RoundRobinDocument): Stage2Draft {
  const { setup } = doc;
  return {
    rows: doc.archers.map((archer) => ({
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
    })),
    ...(doc.teams === undefined ? {} : { teams: teamRowsFromDocument(doc.teams) }),
    updating: {
      update_handicaps: setup.update_handicaps,
      ...(setup.n_lookback === null ? {} : { n_lookback: setup.n_lookback }),
      ...(setup.start_weight === null ? {} : { start_weight: setup.start_weight }),
    },
  };
}
