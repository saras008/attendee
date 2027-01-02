#!/usr/bin/env bash
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
status=0

if command -v pip-audit >/dev/null 2>&1; then
  # OSV accepts versions pinned to upstream source before they reach PyPI.
  # Fail on collection errors as well as known vulnerabilities.
  (cd "$root" && pip-audit --strict --vulnerability-service osv -r requirements.txt) || status=1
else
  echo "pip-audit missing: pip install -r requirements-dev.txt" >&2
  status=1
fi

if command -v npm >/dev/null 2>&1; then
  (cd "$root/frontend" && npm audit --audit-level=high) || status=1
else
  echo "npm missing" >&2
  status=1
fi

if command -v flutter >/dev/null 2>&1; then
  (cd "$root/mobile" && flutter pub deps --style=list >/dev/null && flutter analyze) || status=1
else
  echo "flutter missing" >&2
  status=1
fi

exit "$status"
