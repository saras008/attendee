"""Settings shared by the application and receipt connection pools."""

import base64
import ssl
from ipaddress import ip_address

from sqlalchemy.engine import make_url


def database_connect_args(settings):
    if settings.cluster_node != "secondary":
        return {}
    try:
        host = make_url(settings.database_url).host
        address = ip_address(host)
        if address.is_loopback or address.is_unspecified or address.is_multicast:
            raise ValueError
    except ValueError:
        raise ValueError("Secondary requires the primary IP and valid DB_TLS_CA_B64") from None
    return {"ssl": _database_tls(settings)}


def _database_tls(settings):
    try:
        ca = base64.b64decode(settings.db_tls_ca_b64, validate=True).decode("ascii")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_verify_locations(cadata=ca)
        if not context.get_ca_certs():
            raise ValueError
    except (TypeError, ValueError, ssl.SSLError):
        raise ValueError("Cluster PostgreSQL requires valid DB_TLS_CA_B64") from None
    return context


def request_connection(settings, env):
    """Only the API request engine may use the host-local transaction pool."""
    direct = database_connect_args(settings)
    flag = env.get("CLUSTER_PGBOUNCER", "0")
    if flag == "0":
        return settings.database_url, direct
    url = make_url(settings.database_url)
    if (
        flag != "1"
        or env.get("CLUSTER_CAPACITY_PROFILE") != "32cpu128gb"
        or env.get("ISOLATED_QUEUE_PROCESS") == "1"
        or settings.app_process != "api"
        or settings.cluster_node not in {"primary", "secondary"}
        or url.drivername != "postgresql+asyncpg"
        or url.username != "attendance_api"
        or url.database != "attendance"
        or url.port != 5432
        or url.query
        or (settings.cluster_node == "primary" and url.host != "postgres")
    ):
        raise ValueError("Invalid PgBouncer API configuration")
    # Keep settings.database_url intact for replay probes and bootstrap checks.
    return url.set(host="pgbouncer", port=6432), direct or {"ssl": _database_tls(settings)}


def redis_connect_args(settings):
    if not getattr(settings, "cluster_node", None):
        return {}
    try:
        ca = base64.b64decode(settings.db_tls_ca_b64, validate=True).decode("ascii")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_verify_locations(cadata=ca)
        if not context.get_ca_certs():
            raise ValueError
    except (ValueError, ssl.SSLError):
        raise ValueError("Cluster Redis requires valid DB_TLS_CA_B64") from None
    return {"ssl_ca_data": ca, "ssl_cert_reqs": "required", "ssl_check_hostname": True}
