"""Shared test fixtures: named target setups and a helper that scores a rotation on the model."""

from h2h.models import METRE, YARD, TargetSetup

# Named target setups reused across tests.
PORTSMOUTH = TargetSetup(distance=20, unit=YARD, face_cm=60)  # indoor
WA18 = TargetSetup(distance=18, unit=METRE, face_cm=40)  # indoor
OUTDOOR_70M = TargetSetup(distance=70, unit=METRE, face_cm=122)  # outdoor


def record_whole_rotation(event, score=60):
    """Record every match of an Event's current rotation directly on the model.

    Parameters
    ----------
    event : h2h.models.Event
        Event to record scores on.
    score : int, default=60
        Score given to every archer in the rotation.
    """
    for match in event.matches(event.current_rotation_index):
        event.record_match({p: score for p in match if p is not None})
