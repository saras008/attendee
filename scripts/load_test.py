"""Lightweight production-like load probe using httpx (no extra dependency).

Credentials come from LOAD_TEST_EMAIL / LOAD_TEST_PASSWORD; never pass real
production credentials on the command line.
"""

import argparse
import asyncio
import os
import statistics
import time

import httpx


async def probe(client: httpx.AsyncClient, paths: list[str], deadline: float, results: list[tuple[float, int]]) -> None:
    index = 0
    while time.monotonic() < deadline:
        path = paths[index % len(paths)]
        index += 1
        started = time.perf_counter()
        try:
            response = await client.get(path)
            status = response.status_code
        except httpx.HTTPError:
            status = 0
        results.append((time.perf_counter() - started, status))


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = min(len(ordered) - 1, int(len(ordered) * fraction))
    return ordered[position] * 1000


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.getenv("LOAD_TEST_BASE_URL", "http://127.0.0.1:8000/api/v1"))
    parser.add_argument("--duration", type=int, default=60)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--p95-max-ms", type=int, default=1000)
    parser.add_argument("--error-rate-max", type=float, default=1.0)
    args = parser.parse_args()

    email = os.environ["LOAD_TEST_EMAIL"]
    password = os.environ["LOAD_TEST_PASSWORD"]
    paths = [
        "/admin/dashboard",
        "/admin/system-health",
        "/announcements",
        "/client-portal/overview",
    ]

    async with httpx.AsyncClient(base_url=args.base_url, timeout=30) as client:
        login = await client.post(
            "/auth/login", json={"email": email, "password": password}
        )
        login.raise_for_status()
        token = login.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"

        results: list[tuple[float, int]] = []
        deadline = time.monotonic() + args.duration
        await asyncio.gather(
            *[probe(client, paths, deadline, results) for _ in range(args.concurrency)]
        )

    latencies = [item[0] for item in results]
    errors = sum(1 for _duration, status in results if status < 200 or status >= 400)
    error_rate = (errors / len(results) * 100) if results else 100.0
    print(
        f"requests={len(results)} p50={statistics.median(latencies) * 1000:.1f}ms "
        f"p95={percentile(latencies, 0.95):.1f}ms p99={percentile(latencies, 0.99):.1f}ms "
        f"errors={error_rate:.2f}%"
    )
    if error_rate > args.error_rate_max or percentile(latencies, 0.95) > args.p95_max_ms:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
