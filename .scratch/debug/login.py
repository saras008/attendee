import asyncio,time,sys,statistics
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from app.api.v1 import auth as a
from app.core.security import hash_password
p=NS(email="demo@example.invalid",password="synthetic")
u=NS(is_active=True,password_hash=hash_password(p.password))
db=NS(execute=AsyncMock(return_value=NS(scalar_one_or_none=lambda:u)))
a.enforce_rate_limit=AsyncMock()
a.lock_owner=AsyncMock(return_value=u)
if 'verify' in sys.argv:a.verify_password=lambda *_:True
if 'query' in sys.argv:a.select=lambda *_:NS(where=lambda *_:None)
async def run():
 times=[]
 for i in range(8):
  start=time.perf_counter()
  await a._authenticate(p,db)
  times.append((time.perf_counter()-start)*1000)
 m=statistics.median(times)
 print('median ms',round(m,2))
 assert m<16.7,'over one frame'
asyncio.run(run())
