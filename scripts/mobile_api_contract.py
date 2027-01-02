"""Check Dart API declarations and typed requests against local FastAPI, without a server."""

import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "mobile/lib"
DECL = re.compile(r"static (?:const|String) (\w+)(?:\([^)]*\) =>| =)\s*'([^']+)'")
CALL = re.compile(
    r"\.(get|post|patch|delete|put|fetch)(?:<([^\n(]+?)>)?\(\s*"
    r"|\b(fetchOffsetList)\(\s*"
)
PARAM = re.compile(r"\$\{[^{}]+\}|\$\w+")
API = re.compile(r"ApiEndpoints\.(\w+)")
# Calls made via a variable rather than a path expression. Keep these limited
# to known helpers. Any new forwarding site must be reviewed.
FORWARDED = {
    ("auth_remote_data_source", "path"): ["deviceLogin", "deviceReplacement", "authRefresh"],
    ("device_access_repository", "path"): ["transfer"],
    ("attendance_repository_impl", "path"): ["attendanceCheckIn", "attendanceCheckOut"],
    ("leave_repository", "approve"): ["leaveRequestApprove", "leaveRequestReject"],
    ("cleaning_repository", "path"): ["cleaningChecklists", "/cleaning/photos", "cleaningIssues"],
    ("operation_sync_service", "current.path"): [
        "cleaningChecklists",
        "/cleaning/photos",
        "cleaningIssues",
        "guardScans",
        "guardSos",
    ],
    ("shift_responses", "path"): ["shiftSwaps", "shiftResponses", "/shift-matrix/swaps/{}/reply"],
    ("clarifications_repository", "path"): [
        "clarifications",
        "/attendance/clarifications/duties",
        "/attendance/clarifications/pending",
    ],
}


def schema():
    """Load mounted routes in an empty working directory, with no app lifespan or real DSNs."""
    with tempfile.TemporaryDirectory() as home:
        env = {
            "PATH": os.environ["PATH"],
            "HOME": home,
            "APP_ENV": "test",
            "SECRET_KEY": secrets.token_hex(32),
            "BOOTSTRAP_ADMIN_PASSWORD": "Aa1!" + secrets.token_hex(16),
            "DATABASE_URL": "postgresql+asyncpg://invalid@127.0.0.1:1/attendance_test",
            "REDIS_URL": "redis://127.0.0.1:1/0",
        }
        command = (
            "import sys,json; sys.path.insert(0,sys.argv[1]);"
            "from app.main import app; print(json.dumps(app.openapi()))"
        )
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-I", "-c", command, str(ROOT)], cwd=home, env=env
            )
        )


def render(value, names):
    def replace(match):
        expr = match[0][1:].strip("{}")
        api = API.match(expr)
        if api:
            return names[api[1]]
        return names.get(expr, "{}")

    return PARAM.sub(replace, value)


def declarations(lib):
    source = (lib / "core/network/api_endpoints.dart").read_text()
    names = {}
    for name, path in DECL.findall(source):
        names[name] = render(path, names)
    if not names or len(names) != len(re.findall(r"static (?:const|String) \w+", source)):
        raise ValueError("Check syntax of ApiEndpoints declarations")
    return names


def expand(file, arg, names):
    local = {**names, "root": names.get("clarifications")}
    if file == "support_repository" and arg == "'$_path${request.suffix}'":
        return [local["_path"] + s for s in ("", "/{}/status", "/{}/replies")]
    if arg in ("root", "_path"):
        return [local[arg]]
    if arg.startswith("'"):
        return [render(arg[1:-1], local)]
    if api := API.match(arg):
        return [names[api[1]]]
    choices = FORWARDED.get((file, arg))
    if not choices:
        raise ValueError(f"Unmapped client path at {file}: {arg}")
    return [value if value.startswith("/") else names[value] for value in choices]


def calls(file, names):
    source = file.read_text()
    if file.stem == "support_repository":
        root = re.search(r"static const _path = '([^']+)'", source)
        if not root:
            raise ValueError("Review support ticket path")
        names = {**names, "_path": root[1]}
    for m in CALL.finditer(source):
        verb, shape = m[1], m[2] or ""
        tail = source[m.end() :]
        if not verb and file.stem == "offset_list":
            continue
        if not verb or verb == "fetch":
            if verb and not source[: m.start()].endswith("FieldCache"):
                continue
            if not verb:
                shape = "List"
            verb = "get"
            tail = tail.split(",", 1)[1].lstrip()
        if verb == "delete" and tail.startswith((")", "key:")):
            continue  # local file or secure storage deletion
        arg = re.match(r"'[^']+'|[\w.]+", tail)
        if not arg:
            raise ValueError(f"Unrecognized path argument at {file}")
        if (file.stem, arg[0]) in (
            ("direct_image_uploader", "url"),  # presigned PUT to object storage
            ("offset_list", "path"),
            ("field_cache", "path"),  # resolved at the call site
            ("driver_repository", "'/driver/$path'"),  # resolved below
        ):
            continue
        for route in expand(file.stem, arg[0], names):
            yield verb, route, shape, tail.split(";", 1)[0]
    if "driver" in file.parts and "presentation" in file.parts:
        for m in re.finditer(r"(\.send|\.read|\bproof)\(\s*'([^']+)'", source):
            verb = "post" if m[1] == ".send" else "get"
            prefix = "trips/{}" if verb == "post" else "trips/{}/evidence"
            yield verb, "/driver/" + render(m[2], {"path": prefix}), "", ""


def resolve(routes, path):
    # A constant may fill a template segment (e.g. /revoke), never the reverse.
    if not path.startswith("/"):
        return {}
    if path in routes:
        return routes[path]
    parts = path.removeprefix("/").split("/")
    for pattern, operations in routes.items():
        segments = pattern.removeprefix("/").split("/")
        if len(parts) == len(segments) and all(
            actual and (expected == "{}" or actual == expected)
            for actual, expected in zip(parts, segments, strict=True)
        ):
            return operations
    return {}


def model_of(message, schemas):
    model = message.get("content", {}).get("application/json", {}).get("schema", {})
    if "$ref" in model:
        return schemas.get(model["$ref"].rsplit("/", 1)[-1], {})
    return model


# Only direct keys of the data map satisfy a top-level OpenAPI requirement.
# Treat a top-level spread or an incomplete literal as dynamic.
MAP_TOKEN = re.compile(
    r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|\.\.\.|[{}()[\]]""",
    re.DOTALL,
)


def body_keys(source):
    keys = set()
    depth = 0
    for token in MAP_TOKEN.finditer(source):
        value = token[0]
        if value in ("{", "[", "("):
            depth += 1
        elif value in ("}", "]", ")"):
            if not depth:
                return keys if value == "}" else None
            depth -= 1
        elif not depth:
            if value == "...":
                return None
            if value.startswith(("'", '"')) and source[token.end():].lstrip().startswith(":"):
                keys.add(value[1:-1])
    return None


def problems(op, shape, arguments, schemas):
    for p in op.get("parameters", []):
        if p["in"] == "query" and p.get("required") and f"'{p['name']}'" not in arguments:
            yield f"missing query {p['name']}"
    if op.get("requestBody", {}).get("required") and arguments and "data:" not in arguments:
        yield "missing body"
    # Compare statically named fields only. A spread or a DTO may supply
    # additional keys; those need separate serialization tests.
    literal = re.search(r"data:\s*(?:const )?\{", arguments)
    if literal and (keys := body_keys(arguments[literal.end() :])) is not None:
        model = model_of(op.get("requestBody", {}), schemas)
        for key in sorted(set(model.get("required", [])) - keys):
            yield f"missing body field {key}"
    for status, response in op.get("responses", {}).items():
        if not status.startswith("2"):
            continue
        kind = model_of(response, schemas).get("type")
        if (
            kind == "array"
            and shape.startswith("Map")
            or kind == "object"
            and shape.startswith("List")
        ):
            yield f"expected {kind}, received Dart {shape}"


def check(lib, spec):
    names = declarations(lib)
    schemas = spec.get("components", {}).get("schemas", {})
    routes = {
        re.sub(r"\{[^}]+\}", "{}", path.removeprefix("/api/v1")): operations
        for path, operations in spec["paths"].items()
        if path.startswith("/api/v1/")
    }
    errors = [
        f"unmounted declaration {key}: {path}"
        for key, path in names.items()
        if not resolve(routes, path)
    ]
    inventory = set()
    for f in sorted(lib.rglob("*.dart")):
        for verb, path, shape, args in calls(f, names):
            key = f"{f.relative_to(lib)} {verb.upper()} {path}"
            op = resolve(routes, path).get(verb)
            if op is None:
                errors.append(f"{key}: not mounted")
            else:
                errors.extend(f"{key}: {msg}" for msg in problems(op, shape, args, schemas))
            group = f.relative_to(lib).parts
            label = group[1] if group[0] == "features" else "/".join(group[:2])
            inventory.add((label, verb, path))
    features = {p.name for p in (lib / "features").iterdir() if p.is_dir()}
    covered = {group for group, _, _ in inventory}
    if not features or not inventory:
        errors.append("missing mobile feature sources")
    for group in sorted(features - covered):
        errors.append(f"review feature without mapped client calls: {group}")
    return names, sorted(inventory), errors


if __name__ == "__main__":
    names, inventory, errors = check(LIB, schema())
    print(len(names), "declarations,", len({(v, p) for _, v, p in inventory}), "method/path pairs")
    print(dict(sorted(Counter(group for group, _, _ in inventory).items())))
    for error in errors:
        print(error, file=sys.stderr)
    sys.exit(1 if errors else 0)
