"""Use the shared campus map for the tutorial's 01 target and reach checks."""
from .motion import ControlError, world

GAME = "arcade-1"


def at_cabinet(pose):
    campus = world("campus")
    obj = campus.objects[GAME]
    return pose["floor"] == "campus" and campus.distance(obj, pose) < obj["interactionRadius"]


def approach():
    # A walkable point on the control side, used by routing and the compass.
    obj = world("campus").objects[GAME]
    rect = obj["footprint"]
    return (rect["x"] + rect["w"] + 24, rect["y"] + rect["h"]/2, obj["interactionRadius"])


def validate_board(board, first):
    """The shared 7×7 game must have no opening match and one scoring guided swap."""
    error = "첫 교환 정보가 올바르지 않아요."
    if (not isinstance(board, str) or len(board) != 49 or not set(board) <= set("012345")
            or not isinstance(first, list) or len(first) != 2
            or not all(type(i) is int and 0 <= i < 49 for i in first)):
        raise ControlError(error)
    a, b = first
    if abs(a // 7 - b // 7) + abs(a % 7 - b % 7) != 1:
        raise ControlError(error)
    cells = list(board)

    def matched():
        return any(cells[i] == cells[i+d] == cells[i+2*d]
                   for d in (1, 7) for i in range(49-2*d) if d == 7 or i % 7 < 5)

    if matched():
        raise ControlError(error)
    cells[a], cells[b] = cells[b], cells[a]
    if not matched():
        raise ControlError(error)
