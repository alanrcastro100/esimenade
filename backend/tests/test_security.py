from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.config import settings
from tests.test_student_flow import (
    _login_headers,
    _upload_and_optionally_publish_exam,
    test_ctx,  # noqa: F401
)


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    rate_limit.clear_all()
    yield
    rate_limit.clear_all()


def test_media_exposes_only_images_and_sends_security_headers(test_ctx):  # noqa: F811
    client: TestClient = test_ctx[0]
    assert client.get("/media/esimenade.db").status_code == 404
    assert client.get("/media/images/%2e%2e/esimenade.db").status_code == 404
    headers = client.get("/api/health").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"


@pytest.mark.parametrize(
    "secret,claims",
    [
        ("esimenade-dev-secret-change-in-production", {}),
        (None, {"aud": "outro"}),
        (None, {"iss": "outro"}),
        (None, {"exp": None}),
    ],
)
def test_rejects_forged_or_incomplete_tokens(test_ctx, secret, claims):  # noqa: F811
    client: TestClient = test_ctx[0]
    payload = {
        "sub": "1",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        **claims,
    }
    payload = {k: v for k, v in payload.items() if v is not None}
    token = jwt.encode(payload, secret or settings.jwt_secret_key, algorithm="HS256")
    res = client.get("/api/admin/exams", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_login_is_rate_limited(test_ctx):  # noqa: F811
    client: TestClient = test_ctx[0]
    body = {"email": settings.seed_student_email, "password": "errada"}
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_blank_titles_are_rejected(test_ctx):  # noqa: F811
    client: TestClient = test_ctx[0]
    admin = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)
    exam_id, _ = _upload_and_optionally_publish_exam(client, admin, publish=False)
    res = client.patch(f"/api/admin/exams/{exam_id}", headers=admin, json={"title": "   "})
    assert res.status_code == 422


def test_open_attempts_are_frozen_while_exam_is_under_review(test_ctx):  # noqa: F811
    client: TestClient = test_ctx[0]
    admin = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)
    student = _login_headers(client, settings.seed_student_email, settings.seed_student_password)
    exam_id, questions = _upload_and_optionally_publish_exam(client, admin)

    def start(mode: str) -> int:
        res = client.post(
            f"/api/exams/{exam_id}/attempts", headers=student, json={"correction_mode": mode}
        )
        return res.json()["attempt_id"]

    done, pending = start("final"), start("immediate")
    assert client.post(f"/api/attempts/{done}/finish", headers=student).status_code == 200

    client.post(f"/api/admin/exams/{exam_id}/unpublish", headers=admin)
    answer = {"question_id": questions[0]["id"], "selected_option": "B"}
    blocked = client.post(f"/api/attempts/{pending}/answers", headers=student, json=answer)
    assert blocked.status_code == 409
    assert "correct_option" not in blocked.text
    assert client.get(f"/api/attempts/{pending}", headers=student).status_code == 409
    assert client.post(f"/api/attempts/{pending}/finish", headers=student).status_code == 409
    # relatório já concluído continua acessível
    assert client.post(f"/api/attempts/{done}/finish", headers=student).status_code == 200

    client.patch(
        f"/api/admin/questions/{questions[0]['id']}",
        headers=admin,
        json={"clear_correct_option": True},
    )
    assert client.post(f"/api/attempts/{done}/finish", headers=student).status_code == 409
