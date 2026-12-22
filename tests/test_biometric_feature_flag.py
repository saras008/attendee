import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.services import biometric_administration, pipeline
from app.core.config import get_settings
from tests.conftest import engine


def test_model_health_reports_disabled_when_feature_flag_is_off(seed):
    async def load():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            return await biometric_administration.model_health(db)

    health = asyncio.run(load())
    assert health["status"] == "disabled"
    assert health["enabled"] is False
    assert health["ready"] is False


def test_face_pipeline_is_never_built_when_feature_flag_is_off(monkeypatch):
    def fail_build():
        raise AssertionError("face models must not load while biometrics are disabled")

    monkeypatch.setattr(pipeline, "_build_face_pipeline", fail_build)
    monkeypatch.setattr(get_settings(), "biometric_enabled", False)
    assert pipeline.get_face_pipeline() is None


def test_biometric_routes_return_503_when_feature_flag_is_off(client, seed, employee):
    from app.biometrics.services.pipeline import get_face_pipeline

    client.app.dependency_overrides.pop(get_face_pipeline, None)
    response = client.post(
        "/api/v1/biometrics/me/enrollment-sessions", headers=employee["headers"]
    )
    assert response.status_code == 503, response.text
    assert "dinonaktifkan" in response.text
