API_VERSION = "1.0.0"
API_VERSION_HEADER = "X-API-Version"

# Map a route prefix to a Sunset date (RFC 8594). Empty until an endpoint is
# formally deprecated; adding an entry does not remove the route.
DEPRECATED_ROUTES: dict[str, str] = {}
