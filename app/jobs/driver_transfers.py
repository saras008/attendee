"""Process scheduled changes repeatedly, including those deferred by active duties."""
import asyncio
import logging
from pathlib import Path
import sys
import time

HEARTBEAT = Path("/tmp/driver-transfer-heartbeat")


async def serve():
    from app.driver.transfers import run

    while True:
        try:
            await asyncio.wait_for(run(), timeout=120)
            HEARTBEAT.touch()
        except Exception as exc:
            logging.error("Driver transfer cycle failed (%s)", type(exc).__name__)
        await asyncio.sleep(60)


if __name__ == "__main__":
    if "--health" in sys.argv:
        sys.exit(0 if HEARTBEAT.is_file() and time.time() - HEARTBEAT.stat().st_mtime < 240 else 1)
    asyncio.run(serve())
