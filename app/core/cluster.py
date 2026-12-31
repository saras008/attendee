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
        ca = base64.b64decode(settings.db_tls_ca_b64, validate=True).decode("ascii")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_verify_locations(cadata=ca)
        if not context.get_ca_certs():
            raise ValueError
    except (ValueError, ssl.SSLError):
        raise ValueError("Secondary requires the primary IP and valid DB_TLS_CA_B64") from None
    return {"ssl": context}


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
