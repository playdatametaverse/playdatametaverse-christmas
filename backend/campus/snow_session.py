"""Private, connection-scoped input. Inventory and hit authority live outside this object."""
import asyncio
import logging
import time
from uuid import uuid4

from django.db import DatabaseError
from django.conf import settings
from redis.exceptions import RedisError

from . import snowball, snowball_inventory as stock, socket_db
from .motion import ControlError
from .snow_arena import zone
from .snow_combat import combat


class SnowSession:
    def __init__(self, socket, cluster):
        self.socket = socket
        self.cluster = cluster
        self.held = []
        self.seq = -1
        self.paused = False
        self.revision = 0
        self.retry_at = 0
        self.retry_delay = 1
        self.until = self.next_fire = self.refresh_at = 0
        self.visit = self.counts = None
        self.warm = self.blocked = False
        self.rejected = None

    def stop(self):
        self.held.clear()
        self.rejected = None

    def input(self, data, now):
        keys = data.get("snowKeys", [])
        if not isinstance(keys, list) or len(keys) > 2 or any(k not in ("z", "f") for k in keys) or len(set(keys)) != len(keys):
            raise ControlError("눈덩이 키를 확인해 주세요.")
        if "snowKeys" in data:
            seq = data.get("snowSeq")
            if type(seq) is not int or not 0 <= seq < 2**53:
                raise ControlError("눈덩이 입력 순번을 확인해 주세요.")
            if seq <= self.seq:
                return False
            self.seq = seq
        if now > self.until:
            self.held.clear()
        self.held = [k for k in self.held if k in keys] + [k for k in keys if k not in self.held]
        if not self.held or self.held[-1] != self.rejected:
            self.rejected = None
        self.until = now + .35
        return True

    async def recover_inventory(self):
        if (self.paused or self.counts is not None or not settings.SNOW_ARENA_EVENT_UUID
                or time.monotonic() < self.retry_at):
            return
        try:
            await self.inventory()
        except ControlError:
            self.retry_at = time.monotonic() + self.retry_delay
            self.retry_delay = min(15, self.retry_delay * 2)
        else:
            self.retry_delay = 1

    async def refresh(self, force=False):
        s = self.socket
        visit = s.arena.visit
        warm = zone(s.controller.pose) == "warm"
        if self.visit != visit:
            self.stop()
            self.blocked = False
            s.state.pop("combat", None)
        if not visit:
            self.visit = None
            return
        if not force and visit == self.visit and warm == self.warm and time.monotonic() < self.refresh_at:
            return
        op = "enter" if visit != self.visit else ("warm" if warm else "leaveWarm")
        if self.paused and visit == self.visit:
            op = "pause"
        self.refresh_at = time.monotonic() + (10 if op == "pause" else .1)
        try:
            status, state = await combat(self.cluster, visit, op, int(warm))
            if status == "missing":
                # Never recreate an expired visit with zero damage in the arena.
                await s.close(code=1011)
                state = {"unavailable": True}
            else:
                self.visit, self.warm = visit, warm
        except ControlError:
            state = {"unavailable": True}
        s.state["combat"] = {**state, "warming": warm}
        self.blocked = state.get("frozen", True)
        if self.blocked:
            self.stop()
            c = s.controller
            c.keys.clear()
            c.route.clear()
            c.pose.update(moving=False, running=False, guarding=False)

    async def inventory(self, action=None, big=False):
        s = self.socket
        try:
            if action is None:
                self.counts = await socket_db.run(stock.balance, s.user)
                return self.counts
            self.counts, changed = await socket_db.run(stock.change, s.user.pk, action, s.session_user, self.revision, big)
            return changed
        except DatabaseError as exc:
            self.counts = None
            self.stop()
            self.retry_at = time.monotonic() + 1
            logging.getLogger(__name__).exception("Snow inventory unavailable for action %s", action)
            raise ControlError("눈덩이 재고를 확인하지 못했어요.") from exc

    async def fire(self, aim, guarding):
        s = self.socket
        now = time.monotonic()
        if now > self.until:
            self.held.clear()
        if getattr(self.socket, 'event_end', None) is not None and time.time() >= self.socket.event_end:
            return
        if not self.held or self.rejected or now < self.next_fire or guarding or self.blocked:
            return
        c = s.controller
        if c.interior or c.pending_transfer or s.state.get("inArcade") or s.state.get("studying"):
            self.stop()
            return
        key = self.held[-1]
        big = key == "f"
        if (big and not s.arena.visit) or zone(c.pose) == "warm" or self.paused:
            return
        if s.arena.visit:
            await self.refresh(force=True)
            if self.blocked:
                return
        if self.counts is None or not settings.SNOW_ARENA_EVENT_UUID:
            self.stop()
            return
        action = uuid4()
        shot = snowball.launch(action, s.player_id, c.pose, aim, bool(s.arena.visit), big=big)
        shot["freezeRevision"] = self.revision
        gate = f"campus:snowfire:{s.user.pk}"
        try:
            async with asyncio.timeout(.5):
                redis = self.cluster.redis_client()
                if not await redis.set(gate, action.hex, nx=True, px=5000):
                    return
        except (ValueError, TimeoutError, RedisError) as exc:
            self.rejected = key
            raise ControlError("눈싸움 상태를 확인할 수 없어요.") from exc
        cooldown = 0
        try:
            if await self.inventory(action, big=big):
                cooldown = 500
                self.next_fire = time.monotonic()+.5
                await s.launch_snow(shot)
                await s.send_packet({"type": "snow_approved", "id": action.hex, "inventory": self.counts})
                await s.touch_activity(wait=False)
        except ControlError as exc:
            self.rejected = key
            if isinstance(exc.__cause__, DatabaseError):
                # An ambiguous commit must not be followed by an immediate new shot.
                cooldown = 5000
            raise
        finally:
            try:
                async with asyncio.timeout(.5):
                    await redis.eval("""
                        if redis.call('GET',KEYS[1])==ARGV[1] then
                            return redis.call('PEXPIRE',KEYS[1],ARGV[2])
                        end
                    """, 1, gate, action.hex, cooldown)
            except (RedisError, TimeoutError):
                logging.getLogger(__name__).warning("Shot lease will expire for %s", action)
