"""One Redis key per visit. Redis TIME is shared across movement processes."""
import asyncio

from redis.exceptions import RedisError

from .motion import ControlError

SCRIPT = """
local t=redis.call('TIME')
local now=t[1]*1000+math.floor(t[2]/1000)
local key=KEYS[1]
local op=ARGV[1]
local raw=redis.call('HMGET',key,'damage','thaw','warm','hit','paused')
if not raw[1] and op~='enter' then return {'missing'} end
local damage=tonumber(raw[1] or 0)
local thaw=tonumber(raw[2] or 0)
local warm=tonumber(raw[3] or 0)
local hit=tonumber(raw[4] or 0)
-- Only the owner resumes a visit. Late projectiles cannot unpause it.
local paused=tonumber(raw[5] or 0)
if paused>0 then
  if op=='hit' then return {'pass'} end
  if op=='pause' then
    now=paused
  else
    local elapsed=now-paused
    if thaw>0 then thaw=thaw+elapsed end
    if warm>0 then warm=warm+elapsed end
    if hit>0 then hit=hit+elapsed end
    paused=0
  end
elseif op=='pause' then
  paused=now
end
if thaw>0 and now>=thaw then
  damage=0
  if now>=thaw+2000 then thaw=0 end
end
if warm>0 and thaw<=now then
  local steps=math.floor((now-warm)/300)
  damage=math.max(0,damage-steps)
  warm=warm+steps*300
end
local result='state'
if op=='hit' then
  if warm>0 then return {'wall'} end
  if thaw>now then return {'frozen'} end
  if thaw>0 then return {'pass'} end
  if tonumber(ARGV[2])==0 then return {'guard'} end
  if not redis.call('SET',KEYS[2],key,'NX','EX',30) then return {'duplicate'} end
  damage=math.min(10,damage+tonumber(ARGV[2]))
  hit=now
  if damage==10 then thaw=now+5000 end
  result='hit'
elseif op=='warm' or (op=='enter' and ARGV[2]=='1') then
  if warm==0 then warm=now end
elseif op=='leaveWarm' then warm=0 end
redis.call('HSET',key,'damage',damage,'thaw',thaw,'warm',warm,'hit',hit,'paused',paused)
redis.call('EXPIRE',key,120)
return {result,damage,thaw,hit,now}
"""


async def combat(cluster, visit, op="read", value=0, shot=None, *, include_time=False):
    key = "campus:snowfight:" + visit
    keys = [key, "campus:snowhit:" + shot] if shot else [key]
    try:
        async with asyncio.timeout(.5):
            result = await cluster.redis_client().eval(SCRIPT, len(keys), *keys, op, value)
    except (RedisError, TimeoutError, ValueError) as exc:
        raise ControlError("눈싸움 상태를 확인할 수 없어요.") from exc
    status = result[0].decode()
    if len(result) == 1:
        return status, None
    _, damage, thaw, hit, now = result
    state = {"damage": damage, "frozen": thaw > now, "frozenUntil": thaw,
             "protectedUntil": thaw + 2000 if thaw else 0, "lastHit": hit}
    if include_time:
        state["serverTime"] = now
    return status, state
