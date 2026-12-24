"""Only the launching process runs the flight, independently of its socket."""
import asyncio
import math
import time
from functools import lru_cache

from campus_control.service import async_state as freeze_state

from .motion import ControlError, LOOK_DIRECTIONS, SPEED, World, ground_vector, rect_distance, world
from .snow_arena import GATE_X, ROOMS, zone
from .snow_combat import combat

VECTORS = {name: vector for vector, name in LOOK_DIRECTIONS.items()}


def guarded(active, facing, dx, dy):
    # Compare the incoming direction and facing in screen space, before map tilt.
    angle = active.data["angle"]
    x = -(math.cos(angle)*dx - math.sin(angle)*dy)
    y = -(math.sin(angle)*dx + math.cos(angle)*dy) * active.data["tilt"]
    gx, gy = VECTORS[facing]
    return gx*x + gy*y >= abs(gx*y - gy*x) - 1e-9


@lru_cache(maxsize=16)
def flight_map(floor, big):
    data = world(floor).data
    return World({**data, "radius": data["radius"] * (1.5 if big else .5)})


def wall(track, x, y, arena):
    if not track.walkable(x, y):
        return True
    if track.data["id"] != "campus":
        return False
    radius = track.data["radius"]
    area = zone({"floor": "campus", "x": x, "y": y})
    return (area == "warm" or (area != "outside") != arena
            or rect_distance(ROOMS["meeting-l2-a"], x, y) <= radius
            or (abs(x-GATE_X) <= radius and area in ("arena", "outside")
                and ROOMS["corridor"]["y"] <= y <= ROOMS["corridor"]["y"] + ROOMS["corridor"]["h"]))


def contacts(players, shot, start, end):
    """Order player contacts by distance along the flight path."""
    dx, dy = shot["dx"], shot["dy"]
    active = world(shot["floor"])
    body = active.data["radius"]
    radius = shot["radius"]
    # Only widen player contact across the path. Small shots already had a 1.5x allowance.
    lateral_scale = 1.5 if shot["big"] else 3.0
    hits = []
    for pid, player in players:
        if (pid == shot["actorId"] or player["floor"] != shot["floor"]
                or bool(player.get("arenaVisit")) != shot["arena"]):
            continue
        x, y = player["x"]-shot["x"], player["y"]-shot["y"]
        front, side = dx*x+dy*y, abs(dx*y-dy*x)
        side /= lateral_scale
        # Keep tangencies out despite rotation rounding.
        if front < start or side >= radius + body - 1e-9:
            continue
        distance = max(start, front-math.sqrt((radius+body)**2-side**2))
        if distance > end:
            continue
        damage = (10 if side <= radius + 1e-9 else 5) if shot["big"] else 1
        if player.get("guarding") and guarded(active, player.get("aim") or player["dir"], dx, dy):
            damage = 0
        hits.append((distance, pid, player.get("arenaVisit"), damage))
    return sorted(hits)


async def fly(shot, players, cluster, emit, event_end=None):
    track = flight_map(shot["floor"], shot["big"])
    guide = track.objects.get("campus-guide-kkuwang") if not shot["arena"] and not shot["big"] else None
    start = 0
    began = time.monotonic()
    while True:
        await asyncio.sleep(1/30)
        end = min(shot["range"] or math.inf, (time.monotonic()-began)*shot["speed"])
        reason = None
        target = None
        pause = await freeze_state()
        if event_end is not None and time.time() >= event_end:
            return
        if pause["paused"] or pause["revision"] != shot["freezeRevision"]:
            reason = "paused"
            end = start
        else:
            # Steps shorter than the smallest radius also catch zero-width walls.
            steps = max(1, math.ceil((end-start)/2))
            for i in range(steps+1):
                d = start+(end-start)*i/steps
                x, y = shot["x"]+shot["dx"]*d, shot["y"]+shot["dy"]*d
                if wall(track, x, y, shot["arena"]):
                    end, reason = d, "wall"
                    # The guide already blocks movement. Reuse its footprint for snowballs.
                    if guide and rect_distance(guide["footprint"], x, y) < shot["radius"]:
                        target, reason = guide["id"], "hit"
                    break
            for d, pid, visit, damage in contacts(players(), shot, start, end):
                if reason and d >= end:
                    break
                result = "hit" if damage else "guard"
                if visit:
                    try:
                        result, _ = await combat(cluster, visit, "hit", damage, shot["id"],
                                                 shooter=shot.get("_shooter"))
                    except ControlError:
                        result = "unavailable"
                    if result in ("pass", "missing"):
                        continue
                target, reason, end = pid, result, d
                break
        if reason or end == shot["range"]:
            await emit({"type": "snow_end", "id": shot["id"], "reason": reason or "range",
                        "targetId": target, "arena": shot["arena"], "freezeRevision": shot["freezeRevision"],
                        "floor": shot["floor"], "x": shot["x"]+shot["dx"]*end,
                        "y": shot["y"]+shot["dy"]*end})
            return
        start = end


def launch(action, actor, pose, direction, arena, *, big=False):
    floor = pose["floor"]
    vx, vy = ground_vector(world(floor), *VECTORS[direction])
    scale = math.hypot(vx, vy)
    dx, dy = vx / scale, vy / scale
    return {"type": "snow_fire", "id": action.hex, "actorId": actor, "big": big, "arena": arena,
            "floor": floor, "x": pose["x"], "y": pose["y"], "dx": dx, "dy": dy,
            "speed": SPEED*scale*(2.5 if big else 4), "range": None if big else SPEED*scale*2,
            "radius": flight_map(floor, big).data["radius"]}
