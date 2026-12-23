"""Christmas tutorial rules."""
from math import hypot

from .motion import ControlError, world
from .tutorial_arcade import GAME, approach, at_cabinet

STEPS = ("NOT_STARTED", "MANAGER_TALK", "GUIDE_TALK", "MARKET_INTRO",
         "GAME01_DONE", "NOTE_BOUGHT", "COMPLETED")
MANAGER, GUIDE, MARKET, TREE = (
    "manager-suhyeon", "campus-guide-kkuwang", "reference-campus-86",
    "christmas-signature-tree",
)


def targets(game):
    return dict(zip(STEPS, (MANAGER, GUIDE, MARKET, game, MARKET, TREE, None)))


ACTIONS = {
    "manager": (0, 3), "guide": (1, 4),
    "cabinet": (3, 6), "start": (3, 7), "swap": (3, None),
    "finish": (3, None), "quit": (3, None), "reshuffle": (3, None), "return": (4, 11),
    "market": (4, 12), "buy": (4, 13), "tree": (5, 15),
    "write": (5, 16), "send": (5, None),
}


def require(condition, message="현재 목표를 다시 확인해 주세요."):
    if not condition:
        raise ControlError(message)


TARGETS = targets(GAME)


def sites():
    objects = world("campus").objects
    manager = objects[MANAGER]
    guide = objects[GUIDE]["footprint"]
    stall = objects[MARKET]
    tree = objects[TREE]
    return {
        MANAGER: (*manager["interactionPoint"], manager["interactionRadius"]),
        GUIDE: (guide["x"] + guide["w"]/2, guide["y"] + guide["h"]/2,
                objects[GUIDE]["interactionRadius"]),
        MARKET: (*stall["interactionPoint"], stall["interactionRadius"]),
        GAME: approach(),
        TREE: (*tree["interactionPoint"], tree["interactionRadius"]),
    }


def validate_action(step, op, pose, panel):
    """Validate only server-owned state. Domain success comes from its own transaction."""
    index, _ = ACTIONS[op]
    # Existing players who already finished game 01 can still use the market.
    if op in ("market", "buy"):
        require(step in ("GUIDE_TALK", "GAME01_DONE"))
    else:
        require(step == STEPS[index])
    if op in ("cabinet", "start", "swap"):
        require(pose and at_cabinet(pose), "01번 게임기 정면으로 가까이 가세요.")
    elif op not in ("finish", "quit", "reshuffle", "return"):
        x, y, radius = sites()[TARGETS[step]]
        require(pose and pose["floor"] == "campus" and hypot(pose["x"]-x, pose["y"]-y) < radius,
                "목표에 조금 더 가까이 가세요.")
    previous = {"start": "cabinet", "return": "result", "buy": "market",
                "write": "tree", "send": "write"}
    if op in previous:
        require(panel == previous[op] or (op == "write" and panel == "write"))
