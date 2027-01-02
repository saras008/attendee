"""Per-process PostgreSQL connection limits shared by Compose and the application."""

from collections.abc import Mapping


def _number(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    value = env.get(name, str(default))
    if not (
        isinstance(value, str)
        and value.isascii()
        and value.isdecimal()
        and len(value) <= len(str(high))
        and low <= int(value) <= high
    ):
        raise ValueError(f"{name} must be an integer between {low} and {high}")
    return int(value)


def ping_idle_ms(env: Mapping[str, str]) -> int:
    return _number(env, "DB_POOL_PING_IDLE_MS", 0, 0, 1000)


def api_limits(
    env: Mapping[str, str], *, cluster: bool = True
) -> tuple[dict[str, int], dict[str, int]]:
    """Return bounded request and receipt pools for one API process.

    SQLAlchemy treats size zero and overflow minus one as unbounded.
    Cluster workers keep connections between bursts instead of churning overflow.
    """
    profile = env.get("CLUSTER_CAPACITY_PROFILE", "standard")
    if cluster and profile not in ("standard", "32cpu128gb"):
        raise ValueError("Unknown CLUSTER_CAPACITY_PROFILE")
    large = cluster and profile == "32cpu128gb"
    allowed_proxy_flags = ("0", "1") if large else ("0",)
    if cluster and env.get("CLUSTER_PGBOUNCER", "0") not in allowed_proxy_flags:
        raise ValueError("Invalid CLUSTER_PGBOUNCER for this cluster profile")
    request_size, receipt_size = (8, 2) if cluster else (5, 4)
    if large:
        request_size, receipt_size = 4, 1
    ping_idle_ms(env)  # Validate optional tuning during the same offline preflight.
    timeout = _number(env, "DB_POOL_TIMEOUT_SECONDS", 30, 1, 60)
    pools = (
        {
            "pool_size": _number(env, "DB_POOL_SIZE", request_size, 1, 32),
            "max_overflow": _number(
                env, "DB_MAX_OVERFLOW", 0 if cluster else 10, 0, 0 if large else 10
            ),
            "pool_timeout": timeout,
        },
        {
            "pool_size": _number(env, "DB_RECEIPT_POOL_SIZE", receipt_size, 1, 8),
            "max_overflow": 0,
            "pool_timeout": min(timeout, 5),
        },
    )
    if cluster and (large or "API_WORKERS" in env):
        workers = _number(env, "API_WORKERS", 8 if large else 2, 1, 8 if large else 4)
        request, receipt = pools
        http_slots = workers * (request["pool_size"] + request["max_overflow"])
        receipt_slots = workers * receipt["pool_size"]
        # The optional proxy can retain 32 server connections per host.
        # Replay confirmations always bypass it, including during rollouts.
        if large and (http_slots > 32 or receipt_slots > 8):
            raise ValueError("API pool budget per host exceeded")
        if not large and http_slots + receipt_slots > 32:
            raise ValueError("API pool budget per host exceeded")
    return pools


def session_limits(env: Mapping[str, str], *, cluster: bool, process: str | None) -> dict[str, int]:
    if env.get("ISOLATED_QUEUE_PROCESS") == "1":
        # One unit of work per queue process. Never borrow API overflow.
        return {"pool_size": 1, "max_overflow": 0, "pool_timeout": 30}
    if cluster and process in {"worker", "monitor"}:
        return {"pool_size": 2, "max_overflow": 0, "pool_timeout": 30}
    return api_limits(env, cluster=cluster)[0]
