"""Offline settings and login validation for synthetic staging Compose renderings."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

from pydantic_settings import SettingsError

ROOT = Path(__file__).resolve().parents[1]


def check_startup(api):
    # Do not inherit CI overrides or load the checkout's .env.
    sys.path.insert(0, str(ROOT))
    try:
        with patch.dict(os.environ, api, clear=True):
            from app.core.config import Settings
            from app.schemas.auth import LoginRequest

            settings = Settings(_env_file=None)
            LoginRequest(email=settings.bootstrap_admin_email, password=settings.bootstrap_admin_password)
    except (ValueError, TypeError, SettingsError):
        raise SystemExit("Staging isolation check failed (API settings)") from None
    finally:
        sys.path.pop(0)
