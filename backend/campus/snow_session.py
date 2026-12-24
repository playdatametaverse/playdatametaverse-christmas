"""Private, connection-scoped input. Inventory and hit authority live outside this object."""
import asyncio
import logging
import time
from threading import Event
from uuid import UUID, uuid4

from django.db import DatabaseError
from django.conf import settings
from christmas.access import restricted
from redis.exceptions import RedisError

from . import snowball, snowball_inventory as stock, socket_db
from .motion import ControlError
from .snow_arena import zone
from .snow_combat import combat


# Z/F share one user gate across movement processes. A lease is distinct from
# the action ID so a stale retry cannot release a newer request's gate.
FIRE_LEASE_MS = 5000
COOLDOWN_MS = 500
RESERVE_FIRE = """
if redis.call('EXISTS', KEYS[1], KEYS[2]) > 0 then return 0 end
redis.call('SET', KEYS[1], ARGV[1], 'PX', ARGV[2])
return 1
"""
FINISH_FIRE = """
if tonumber(ARGV[2]) > 0 then
    redis.call('SET', KEYS[2], '1', 'EX', 60)
end
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('PEXPIRE', KEYS[1], ARGV[2])
end
return 0
"""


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
        self.pack = self.visit = self.counts = None
        self.combat_time = None
        self.warm = self.blocked = False
        self.rejected = None
        self.fire_task = None
        self.cancel_shot = Event()
        self.inventory_lock = asyncio.Lock()
        self.closing = False

    def stop(self):
        self.cancel_shot.set()
        self.pack = None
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
        if restricted(getattr(self.socket, "user", None)):
            return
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
        if warm and not self.warm:
            self.cancel_shot.set()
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
            status, state = await combat(self.cluster, visit, op, int(warm), include_time=True)
            if status == "missing":
                # Never recreate an expired visit with zero damage in the arena.
                await s.close(code=1011)
                state = {"unavailable": True}
            else:
                self.visit, self.warm = visit, warm
        except ControlError:
            state = {"unavailable": True}
        # Compare the deadline and the freezing hit on the same Redis clock.
        self.combat_time = state.pop("serverTime", None)
        if self.pack:
            token, deadline = self.pack
            if (self.combat_time is None or not self.near_pile() or self.paused
                    or (state["frozen"] and state["lastHit"] < deadline)):
                self.pack = None
            elif self.combat_time >= deadline:
                self.pack = None
                await self.complete_pack(token)
        s.state["combat"] = {**state, "warming": warm}
        self.blocked = state.get("frozen", True)
        if self.blocked:
            self.stop()
            c = s.controller
            c.keys.clear()
            c.route.clear()
            c.pose.update(moving=False, running=False, guarding=False)

    def near_pile(self):
        c = self.socket.controller
        return bool(self.socket.arena.visit and zone(c.pose) == "packing"
                    and c.world.distance(c.world.objects["arena-pile"], c.pose) <= 48)

    def start_pack(self, args):
        s = self.socket
        c = s.controller
        if self.pack:
            return {"packing": True, "id": self.pack[0].hex}
        if not self.near_pile():
            raise ControlError("눈 뭉치는 방의 눈더미에 가까이 가 주세요.")
        if self.paused or self.blocked or self.combat_time is None or self.counts is None:
            raise ControlError("지금은 눈을 뭉칠 수 없어요.")
        if c.keys or c.route or self.held or time.monotonic() - s.last_jump < s.jump_duration:
            raise ControlError("멈춘 뒤 눈을 뭉쳐 주세요.")
        if self.counts["small"] >= 1000:
            raise ControlError("작은 눈덩이는 1,000개까지 보관할 수 있어요.")
        try:
            token = UUID(str(args.get("actionId")))
        except ValueError as exc:
            raise ControlError("제작 번호를 확인해 주세요.") from exc
        self.pack = (token, self.combat_time + 4000)
        return {"packing": True, "id": token.hex, "durationMs": 4000}

    async def complete_pack(self, token):
        try:
            changed = await self.inventory(token, reason=stock.PACK)
            await self.socket.send_packet({"type": "snow_pack_done", "id": token.hex,
                                           "changed": changed, "inventory": self.counts})
        except ControlError as error:
            await self.socket.send_packet({"type": "control_error", "message": str(error)})

    async def inventory(self, action=None, reason=stock.FIRE, *, cancelled=None, lease_deadline=None):
        # 조회·제작·발사 결과가 뒤바뀌어 잔량이 과거 값으로 돌아가지 않게 한다.
        s = self.socket
        try:
            async with self.inventory_lock:
                if action is None:
                    self.counts = await socket_db.run(stock.balance, s.user)
                    return self.counts
                run = socket_db.run_fire if cancelled is not None else socket_db.run
                self.counts, changed = await run(
                    stock.change, s.user.pk, action, s.session_user, self.revision, reason, s.event_end,
                    cancelled=cancelled, lease_deadline=lease_deadline)
                return changed
        except DatabaseError as exc:
            self.counts = None
            self.stop()
            self.retry_at = time.monotonic() + 1
            logging.getLogger(__name__).exception("Snow inventory unavailable for action %s", action)
            raise ControlError("눈덩이 재고를 확인하지 못했어요.") from exc

    async def request_fire(self, aim, guarding):
        """입력과 자동 발사가 공유하는 단일 진입점. 밀린 입력을 쌓지 않는다."""
        if restricted(getattr(self.socket, "user", None)):
            self.held.clear()
            return
        s = self.socket
        now = time.monotonic()
        if now > self.until:
            self.held.clear()
        if getattr(self.socket, 'event_end', None) is not None and time.time() >= self.socket.event_end:
            return
        if self.closing or not self.held or self.rejected or now < self.next_fire or guarding or self.blocked:
            return
        c = s.controller
        if c.interior or c.pending_transfer or s.state.get("inArcade") or s.state.get("studying"):
            self.stop()
            return
        if self.fire_task and not self.fire_task.done():
            return
        key = self.held[-1]
        big = key == "f"
        if (big and not s.arena.visit) or zone(c.pose) == "warm" or self.paused:
            return
        if s.arena.visit:
            await self.refresh(force=True)
            if self.blocked or self.closing or not self.held:
                return
        if self.counts is None or not settings.SNOW_ARENA_EVENT_UUID:
            self.stop()
            return
        action = uuid4()
        shot = snowball.launch(action, s.player_id, c.pose, aim, bool(s.arena.visit), big=big)
        if s.arena.visit and self.combat_time is not None:
            shot["_shooter"] = (s.arena.visit, self.combat_time)
        shot["freezeRevision"] = self.revision
        self.cancel_shot = Event()
        self.fire_task = asyncio.create_task(self._fire(key, action, shot, self.cancel_shot))

    async def _fire(self, key, action, shot, cancelled):
        try:
            if not cancelled.is_set():
                await self._reserve_and_launch(key, action, shot, cancelled)
        except stock.ShotCancelled:
            pass
        except ControlError as exc:
            if not self.closing and (not cancelled.is_set() or isinstance(exc.__cause__, DatabaseError)):
                if self.held and self.held[-1] == key:
                    self.rejected = key
                await self.socket.send_packet({"type": "control_error", "message": str(exc)})
        except Exception:
            logging.getLogger(__name__).exception("Snow shot failed: %s", action)

    async def _reserve_and_launch(self, key, action, shot, cancelled):
        s = self.socket
        gate = f"campus:snowfire:{s.user.pk}"
        receipt = f"{gate}:{action.hex}"
        lease = uuid4().hex
        # Leave the cooldown inside the lease even if the DB worker stalls.
        deadline = time.monotonic() + (FIRE_LEASE_MS - COOLDOWN_MS) / 1000
        try:
            async with asyncio.timeout(.5):
                redis = self.cluster.redis_client()
                if not await redis.eval(RESERVE_FIRE, 2, gate, receipt, lease, FIRE_LEASE_MS):
                    return
        except (ValueError, TimeoutError, RedisError) as exc:
            raise ControlError("눈싸움 상태를 확인할 수 없어요.") from exc
        cooldown = 0
        try:
            if cancelled.is_set():
                return
            reason = stock.BIG_FIRE if shot["big"] else stock.FIRE
            if await self.inventory(action, reason=reason, cancelled=cancelled, lease_deadline=deadline):
                cooldown = COOLDOWN_MS
                self.next_fire = time.monotonic() + COOLDOWN_MS / 1000
                # 승인 뒤 결빙·퇴장하면 원래 발사 지점을 유지한다. 방향은 항상 입력 기준이다.
                pose = s.controller.pose
                if (not cancelled.is_set() and not self.blocked and not self.paused
                        and not s.controller.interior and pose["floor"] == shot["floor"]
                        and bool(s.arena.visit) == shot["arena"] and zone(pose) != "warm"):
                    shot.update(x=pose["x"], y=pose["y"])
                await s.launch_snow(shot)
                if self.closing:
                    return
                await s.send_packet({"type": "snow_approved", "id": action.hex, "inventory": self.counts})
                await s.touch_activity(wait=False)
        except ControlError as exc:
            if isinstance(exc.__cause__, DatabaseError):
                # An ambiguous commit must not be followed by an immediate new shot.
                cooldown = FIRE_LEASE_MS
            raise
        finally:
            try:
                async with asyncio.timeout(.5):
                    await redis.eval(FINISH_FIRE, 2, gate, receipt, lease, cooldown)
            except (RedisError, TimeoutError):
                logging.getLogger(__name__).warning("Shot lease will expire for %s", action)
