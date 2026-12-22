"""Christmas tutorial rules."""
from math import hypot

from .motion import ControlError

STEPS = ("NOT_STARTED", "MANAGER_TALK", "GUIDE_TALK", "MARKET_INTRO",
         "GAME01_DONE", "NOTE_BOUGHT", "COMPLETED")
MANAGER, GUIDE, MARKET, TREE = (
    "manager-suhyeon", "campus-guide-kkuwang", "tutorial-market",
    "christmas-signature-tree",
)


def targets(game):
    return dict(zip(STEPS, (MANAGER, GUIDE, MARKET, game, MARKET, TREE, None)))


ACTIONS = {
    "manager": (0, 3), "guide": (1, 4), "intro": (2, 5),
    "cabinet": (3, 6), "start": (3, 7), "swap": (3, 8),
    "finish": (3, 9), "quit": (3, None), "reshuffle": (3, None), "return": (4, 11),
    "market": (4, 12), "buy": (4, 13), "tree": (5, 15),
    "write": (5, 16), "send": (5, 17),
}


def require(condition, message="현재 목표를 다시 확인해 주세요."):
    if not condition:
        raise ControlError(message)


def advance(state, data, pose, now, services):
    """Return event numbers only after the corresponding action is accepted."""
    op = data["op"]
    index, event = ACTIONS[op]
    require(state["step"] == STEPS[index])
    if op in ("cabinet", "start", "swap"):
        require(services.at_cabinet(pose), "01번 게임기 정면으로 가까이 가세요.")
    elif op not in ("finish", "quit", "reshuffle", "return"):
        x, y, radius = services.sites[services.targets[state["step"]]]
        require(pose["floor"] == "campus" and hypot(pose["x"]-x, pose["y"]-y) <= radius,
                "목표에 조금 더 가까이 가세요.")
    events = [event] if event else []
    if op in ("manager", "guide", "intro"):
        state["step"] = STEPS[index + 1]
    elif op == "cabinet":
        require(not state["round"])
        state["panel"] = op
    elif op == "start":
        require(state["panel"] == "cabinet" and not state["round"])
        state["round"] = services.game01.start(data)
        state["panel"] = None
    elif op in ("swap", "quit", "reshuffle", "finish"):
        game = state["round"]
        require(game and game["id"] == data.get("roundId"))
        if op == "swap":
            services.game01.first_collection(game, data, now)
        elif op == "reshuffle":
            services.game01.reshuffle(game, now)
        elif op == "quit" and not services.game01.completed(game, now):
            state["round"] = None
            events.append("abandoned")
        else:
            require(services.game01.completed(game, now), "아직 게임이 끝나지 않았어요.")
            services.credit_game(state)
            state.update(step="GAME01_DONE", round=None, panel="result", completedRoundId=game["id"])
            events = [9, 10]
    elif op == "return":
        require(state["panel"] == "result")
        state["panel"] = None
    elif op in ("market", "tree"):
        state["panel"] = op
    elif op == "buy":
        require(state["panel"] == "market")
        services.buy_note(state)
        state.update(step="NOTE_BOUGHT", panel=None, purchaseId=data["id"])
        events.append(14)
    elif op == "write":
        require(state["panel"] == "tree")
        state["panel"] = op
    elif op == "send":
        require(state["panel"] == "write")
        services.register_wish(state, data)
        state.update(step="COMPLETED", panel=None, rewardPending=True)
    return events
