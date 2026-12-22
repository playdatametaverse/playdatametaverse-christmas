"""Damage belongs to a single arena visit. A shot can score only once."""
import asyncio

from redis.exceptions import RedisError

from .motion import ControlError

SCRIPT = """
local key=KEYS[1]
local op=ARGV[1]
local raw=redis.call('HMGET',key,'damage','hit')
if not raw[1] and op~='enter' then return {'missing'} end
local damage=tonumber(raw[1] or 0)
local hit=tonumber(raw[2] or 0)
local result='state'
if op=='hit' then
  if tonumber(ARGV[2])==0 then return {'guard'} end
  if not redis.call('SET',KEYS[2],key,'NX','EX',30) then return {'duplicate'} end
  damage=math.min(10,damage+tonumber(ARGV[2]))
  local t=redis.call('TIME')
  hit=t[1]*1000+math.floor(t[2]/1000)
  result='hit'
end
redis.call('HSET',key,'damage',damage,'hit',hit)
redis.call('EXPIRE',key,120)
return {result,damage,hit}
"""


async def combat(cluster, visit, op="read", value=0, shot=None):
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
    _, damage, hit = result
    return status, {"damage": damage, "lastHit": hit}
