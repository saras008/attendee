"""Operator-scheduled maintenance, independent of database and Redis."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, ValidationError, model_validator

from app.backups import vault

ALTERNATIVE = (
    "Jika SOS belum terkonfirmasi, hubungi petugas piket melalui radio atau telepon lokasi."
)
MODULES = {
    "reports": ("reports",),
    "schedules": ("shift-matrix", "roster", "admin/shifts"),
    "attendance": ("attendance",),
    "administration": ("admin",),
}
ESSENTIAL = (
    "attendance/check-in",
    "attendance/check-out",
    "attendance/sessions",
    "attendance/sync",
    "attendance/emergencies",
    "guard/sos",
    "driver/sos",
    "auth/login",
    "auth/refresh",
)


class Window(BaseModel, extra="forbid"):
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    mode: Literal["read_only", "essential"]
    modules: list[Literal["reports", "schedules", "attendance", "administration"]] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def positive(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("Invalid window")
        return self


def status(settings):
    if (vault.ROOT / "maintenance").exists():
        return {"state": "active", "mode": "restore", "modules": [], "message": ALTERNATIVE}
    path = Path(settings.cleanup_state_path).with_name("maintenance-window.json")
    try:
        window = Window.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        return {"state": "normal"}
    except (ValidationError, OSError):
        return {"state": "active", "mode": "read_only", "modules": [], "message": ALTERNATIVE}
    now = datetime.now(UTC)
    if now >= window.ends_at:
        return {"state": "normal"}
    return {
        **window.model_dump(mode="json"),
        "state": "scheduled" if now < window.starts_at else "active",
        "message": "Simpan antrean luring. Ulangi setelah pemeliharaan dengan ID yang sama. "
        + ALTERNATIVE,
    }


def blocks(state, method, path, prefix):
    if state["state"] != "active":
        return False
    if state["mode"] == "restore":
        return True
    if method in {"GET", "OPTIONS", "HEAD"}:
        return False
    route = path.removeprefix(prefix).strip("/")
    if state["mode"] == "essential" and any(
        route == key or route.startswith(key + "/") for key in ESSENTIAL
    ):
        return False
    return not state["modules"] or any(
        route == key or route.startswith(key + "/")
        for module in state["modules"]
        for key in MODULES[module]
    )
