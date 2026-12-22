"""Use the shared campus map for the tutorial's 01 target and reach checks."""
from .motion import world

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
