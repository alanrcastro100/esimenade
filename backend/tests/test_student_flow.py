from pathlib import Path

from fastapi.testclient import TestClient
import pymupdf as fitz
import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.attempt import Attempt, AttemptAnswer
from app.models.user import User, UserRole
from app.services import exam_service
from app.services.seed import seed_default_users


SECOND_STUDENT_EMAIL = "aluno2@esimenade.com"
SECOND_STUDENT_PASSWORD = "aluno2_password"


def _make_four_question_pdf_with_image() -> bytes:
    """Builds a valid selectable-text ENADE PDF with 4 objective questions and 1 embedded image."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)

    # Question 1 includes an embedded raster image (>= 60x60 so extractor retains it)
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 90, 90), 0)
    pix.clear_with(210)
    page.insert_image(fitz.Rect(60, 125, 150, 215), pixmap=pix)

    q1_q2_text = (
        "QUESTÃO 01\n"
        "Qual estrutura de dados segue o princípio FIFO?\n"
    )
    page.insert_text((50, 90), q1_q2_text, fontsize=11)

    q1_opts_and_rest = (
        "A) Pilha\n"
        "B) Fila\n"
        "C) Árvore binária\n"
        "D) Grafo\n"
        "E) Tabela hash\n\n"
        "QUESTÃO 02\n"
        "Qual protocolo opera na camada de transporte com entrega confiável?\n"
        "A) UDP\n"
        "B) IP\n"
        "C) TCP\n"
        "D) ARP\n"
        "E) ICMP\n\n"
        "QUESTÃO 03\n"
        "Qual complexidade assintótica caracteriza a busca binária em vetor ordenado?\n"
        "A) O(log n)\n"
        "B) O(n)\n"
        "C) O(n log n)\n"
        "D) O(n^2)\n"
        "E) O(2^n)\n\n"
        "QUESTÃO 04\n"
        "Em bancos de dados relacionais, qual comando SQL remove uma tabela inteira e sua estrutura?\n"
        "A) DELETE\n"
        "B) REMOVE\n"
        "C) CLEAR\n"
        "D) SELECT\n"
        "E) DROP TABLE\n"
    )
    page.insert_text((50, 235), q1_opts_and_rest, fontsize=11)

    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def test_ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    images_dir = tmp_path / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(exam_service, "IMAGES_DIR", images_dir)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _pragma(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_default_users(db)
    db.add(
        User(
            name="Segundo Aluno",
            email=SECOND_STUDENT_EMAIL,
            password_hash=hash_password(SECOND_STUDENT_PASSWORD),
            role=UserRole.STUDENT,
        )
    )
    db.commit()
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, TestingSessionLocal
    app.dependency_overrides.clear()


def _login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _upload_and_optionally_publish_exam(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    title: str = "ENADE 2023 — Computação",
    year: int = 2023,
    publish: bool = True,
) -> tuple[int, list[dict]]:
    upload = client.post(
        "/api/admin/exams/upload",
        headers=admin_headers,
        data={"title": title, "year": str(year)},
        files={"file": ("enade_simulado.pdf", _make_four_question_pdf_with_image(), "application/pdf")},
    )
    assert upload.status_code == 201
    exam_id = upload.json()["exam"]["id"]

    detail = client.get(f"/api/admin/exams/{exam_id}", headers=admin_headers)
    assert detail.status_code == 200
    questions = detail.json()["questions"]
    assert len(questions) == 4

    if publish:
        answer_keys = ["B", "C", "A", "E"]
        for q, key in zip(questions, answer_keys, strict=True):
            patch_res = client.patch(
                f"/api/admin/questions/{q['id']}",
                headers=admin_headers,
                json={"correct_option": key},
            )
            assert patch_res.status_code == 200

        pub = client.post(f"/api/admin/exams/{exam_id}/publish", headers=admin_headers)
        assert pub.status_code == 200
        assert pub.json()["status"] == "published"

    return exam_id, questions


def test_draft_exams_are_hidden_and_blocked_for_students(test_ctx):
    client, _ = test_ctx
    admin_headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)
    student_headers = _login_headers(client, settings.seed_student_email, settings.seed_student_password)

    # Unauthenticated access is blocked
    assert client.get("/api/exams").status_code == 401

    draft_id, _ = _upload_and_optionally_publish_exam(
        client,
        admin_headers,
        title="Prova em Rascunho",
        year=2022,
        publish=False,
    )
    published_id, _ = _upload_and_optionally_publish_exam(
        client,
        admin_headers,
        title="Prova Homologada",
        year=2023,
        publish=True,
    )

    # PB06: Student sees ONLY published exams
    exams_res = client.get("/api/exams", headers=student_headers)
    assert exams_res.status_code == 200
    exams = exams_res.json()
    assert len(exams) == 1
    assert exams[0]["id"] == published_id
    assert exams[0]["title"] == "Prova Homologada"
    assert exams[0]["year"] == 2023
    assert exams[0]["question_count"] == 4

    # Starting an attempt on a draft exam is blocked
    blocked = client.post(
        f"/api/exams/{draft_id}/attempts",
        headers=student_headers,
        json={"correction_mode": "immediate"},
    )
    assert blocked.status_code == 404

    # Unpublishing hides it immediately and blocks new attempts
    unpub = client.post(f"/api/admin/exams/{published_id}/unpublish", headers=admin_headers)
    assert unpub.status_code == 200
    assert client.get("/api/exams", headers=student_headers).json() == []
    assert (
        client.post(
            f"/api/exams/{published_id}/attempts",
            headers=student_headers,
            json={"correction_mode": "final"},
        ).status_code
        == 404
    )


def test_immediate_mode_locking_conflict_and_no_answer_key_leakage(test_ctx):
    client, _ = test_ctx
    admin_headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)
    student_headers = _login_headers(client, settings.seed_student_email, settings.seed_student_password)

    exam_id, _ = _upload_and_optionally_publish_exam(client, admin_headers, publish=True)

    # Start attempt in immediate mode (official keys: Q1=B, Q2=C, Q3=A, Q4=E)
    start_res = client.post(
        f"/api/exams/{exam_id}/attempts",
        headers=student_headers,
        json={"correction_mode": "immediate"},
    )
    assert start_res.status_code == 201
    start_body = start_res.json()
    attempt_id = start_body["attempt_id"]
    assert start_body["correction_mode"] == "immediate"
    assert start_body["status"] == "in_progress"
    questions = start_body["questions"]
    assert len(questions) == 4
    assert len(questions[0]["images"]) >= 1

    # Strict non-leakage on attempt creation
    for q in questions:
        assert "correct_option" not in q

    # Answer Q1 correctly (B) -> locked immediately with feedback + correct_option
    q1_id = questions[0]["id"]
    q2_id = questions[1]["id"]
    q3_id = questions[2]["id"]

    ans1 = client.post(
        f"/api/attempts/{attempt_id}/answers",
        headers=student_headers,
        json={"question_id": q1_id, "selected_option": "B"},
    )
    assert ans1.status_code == 200
    assert ans1.json() == {
        "question_id": q1_id,
        "selected_option": "B",
        "is_locked": True,
        "is_correct": True,
        "correct_option": "B",
    }

    # PB08: Re-submitting an already locked question returns 409 Conflict
    conflict = client.post(
        f"/api/attempts/{attempt_id}/answers",
        headers=student_headers,
        json={"question_id": q1_id, "selected_option": "A"},
    )
    assert conflict.status_code == 409

    # Answer Q2 wrongly (A instead of C) -> locked immediately, returns is_correct=False and official key C
    ans2 = client.post(
        f"/api/attempts/{attempt_id}/answers",
        headers=student_headers,
        json={"question_id": q2_id, "selected_option": "A"},
    )
    assert ans2.status_code == 200
    assert ans2.json() == {
        "question_id": q2_id,
        "selected_option": "A",
        "is_locked": True,
        "is_correct": False,
        "correct_option": "C",
    }

    # GET /api/attempts/{attempt_id}: exposes feedback ONLY for locked/answered Q1 & Q2, NEVER for Q3 & Q4
    state_res = client.get(f"/api/attempts/{attempt_id}", headers=student_headers)
    assert state_res.status_code == 200
    state = state_res.json()
    for q in state["questions"]:
        assert "correct_option" not in q
    assert len(state["answers"]) == 2
    answered_ids = {a["question_id"] for a in state["answers"]}
    assert answered_ids == {q1_id, q2_id}
    assert state["answers"][0]["selected_option"] == "B"  # unchanged despite 409 retry

    # Finish attempt (leaving Q3 and Q4 unanswered)
    fin_res = client.post(f"/api/attempts/{attempt_id}/finish", headers=student_headers)
    assert fin_res.status_code == 200
    report = fin_res.json()
    assert report["total_questions"] == 4
    assert report["answered_count"] == 2
    assert report["correct_count"] == 1
    assert report["wrong_count"] == 1
    assert report["unanswered_count"] == 2
    assert report["accuracy_percent"] == 25.0

    # Submitting new answers after finish is rejected with 409 Conflict
    post_finish = client.post(
        f"/api/attempts/{attempt_id}/answers",
        headers=student_headers,
        json={"question_id": q3_id, "selected_option": "A"},
    )
    assert post_finish.status_code == 409


def test_final_mode_upsert_non_leakage_and_consolidated_score_math(test_ctx):
    client, _ = test_ctx
    admin_headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)
    student_headers = _login_headers(client, settings.seed_student_email, settings.seed_student_password)

    exam_id, _ = _upload_and_optionally_publish_exam(client, admin_headers, publish=True)

    # Start attempt in final mode (official keys: Q1=B, Q2=C, Q3=A, Q4=E)
    start_res = client.post(
        f"/api/exams/{exam_id}/attempts",
        headers=student_headers,
        json={"correction_mode": "final"},
    )
    assert start_res.status_code == 201
    attempt_id = start_res.json()["attempt_id"]
    questions = start_res.json()["questions"]
    q1_id, q2_id, q3_id, q4_id = [q["id"] for q in questions]

    for q in questions:
        assert "correct_option" not in q

    # Answer Q1 initially wrong (D), then overwrite with correct (B)
    first_q1 = client.post(
        f"/api/attempts/{attempt_id}/answers",
        headers=student_headers,
        json={"question_id": q1_id, "selected_option": "D"},
    )
    assert first_q1.status_code == 200
    assert first_q1.json() == {
        "question_id": q1_id,
        "selected_option": "D",
        "is_locked": False,
    }
    assert "correct_option" not in first_q1.json()
    assert "is_correct" not in first_q1.json()

    overwrite_q1 = client.post(
        f"/api/attempts/{attempt_id}/answers",
        headers=student_headers,
        json={"question_id": q1_id, "selected_option": "B"},
    )
    assert overwrite_q1.status_code == 200
    assert overwrite_q1.json() == {
        "question_id": q1_id,
        "selected_option": "B",
        "is_locked": False,
    }

    # Answer Q2 correctly (C), Q3 wrongly (E instead of A), and leave Q4 blank
    assert (
        client.post(
            f"/api/attempts/{attempt_id}/answers",
            headers=student_headers,
            json={"question_id": q2_id, "selected_option": "C"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/attempts/{attempt_id}/answers",
            headers=student_headers,
            json={"question_id": q3_id, "selected_option": "E"},
        ).status_code
        == 200
    )

    # Before finishing, GET /api/attempts/{attempt_id} must NOT leak correct_option or is_correct anywhere
    in_progress = client.get(f"/api/attempts/{attempt_id}", headers=student_headers)
    assert in_progress.status_code == 200
    in_progress_body = in_progress.json()
    assert in_progress_body["status"] == "in_progress"
    for q in in_progress_body["questions"]:
        assert "correct_option" not in q
    assert len(in_progress_body["answers"]) == 3
    for ans in in_progress_body["answers"]:
        assert ans["is_locked"] is False
        assert "correct_option" not in ans
        assert "is_correct" not in ans
    q1_saved = next(a for a in in_progress_body["answers"] if a["question_id"] == q1_id)
    assert q1_saved["selected_option"] == "B"

    # Finish attempt -> 2 correct (Q1, Q2), 1 wrong (Q3), 1 unanswered (Q4) => 50.0% accuracy
    finish_res = client.post(f"/api/attempts/{attempt_id}/finish", headers=student_headers)
    assert finish_res.status_code == 200
    report = finish_res.json()
    assert report["total_questions"] == 4
    assert report["answered_count"] == 3
    assert report["correct_count"] == 2
    assert report["wrong_count"] == 1
    assert report["unanswered_count"] == 1
    assert report["accuracy_percent"] == 50.0
    assert report["details"] == [
        {
            "question_id": q1_id,
            "number": 1,
            "selected_option": "B",
            "correct_option": "B",
            "is_correct": True,
        },
        {
            "question_id": q2_id,
            "number": 2,
            "selected_option": "C",
            "correct_option": "C",
            "is_correct": True,
        },
        {
            "question_id": q3_id,
            "number": 3,
            "selected_option": "E",
            "correct_option": "A",
            "is_correct": False,
        },
        {
            "question_id": q4_id,
            "number": 4,
            "selected_option": None,
            "correct_option": "E",
            "is_correct": False,
        },
    ]

    # After completion, GET /api/attempts/{attempt_id} exposes locked answers with is_correct & correct_option
    completed = client.get(f"/api/attempts/{attempt_id}", headers=student_headers)
    assert completed.status_code == 200
    completed_body = completed.json()
    assert completed_body["status"] == "completed"
    assert completed_body["completed_at"] is not None
    for ans in completed_body["answers"]:
        assert ans["is_locked"] is True
        assert "is_correct" in ans
        assert "correct_option" in ans

    # Further answer changes after finish are rejected
    rejected = client.post(
        f"/api/attempts/{attempt_id}/answers",
        headers=student_headers,
        json={"question_id": q1_id, "selected_option": "A"},
    )
    assert rejected.status_code == 409


def test_cross_student_authorization_blocked(test_ctx):
    client, _ = test_ctx
    admin_headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)
    student1_headers = _login_headers(client, settings.seed_student_email, settings.seed_student_password)
    student2_headers = _login_headers(client, SECOND_STUDENT_EMAIL, SECOND_STUDENT_PASSWORD)

    exam_id, _ = _upload_and_optionally_publish_exam(client, admin_headers, publish=True)

    start_res = client.post(
        f"/api/exams/{exam_id}/attempts",
        headers=student1_headers,
        json={"correction_mode": "final"},
    )
    assert start_res.status_code == 201
    attempt_id = start_res.json()["attempt_id"]
    first_qid = start_res.json()["questions"][0]["id"]

    # Student 2 cannot inspect, answer, or finish Student 1's attempt
    assert client.get(f"/api/attempts/{attempt_id}", headers=student2_headers).status_code == 403
    assert (
        client.post(
            f"/api/attempts/{attempt_id}/answers",
            headers=student2_headers,
            json={"question_id": first_qid, "selected_option": "A"},
        ).status_code
        == 403
    )
    assert client.post(f"/api/attempts/{attempt_id}/finish", headers=student2_headers).status_code == 403


def test_admin_delete_exam_cascades_attempts_and_answers(test_ctx):
    client, TestingSessionLocal = test_ctx
    admin_headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)
    student_headers = _login_headers(client, settings.seed_student_email, settings.seed_student_password)

    exam_id, _ = _upload_and_optionally_publish_exam(client, admin_headers, publish=True)

    # Create two attempts (one completed, one in_progress) with saved answers
    att1 = client.post(
        f"/api/exams/{exam_id}/attempts",
        headers=student_headers,
        json={"correction_mode": "immediate"},
    ).json()
    att1_id = att1["attempt_id"]
    q1_id, q2_id = att1["questions"][0]["id"], att1["questions"][1]["id"]

    assert (
        client.post(
            f"/api/attempts/{att1_id}/answers",
            headers=student_headers,
            json={"question_id": q1_id, "selected_option": "B"},
        ).status_code
        == 200
    )
    assert client.post(f"/api/attempts/{att1_id}/finish", headers=student_headers).status_code == 200

    att2 = client.post(
        f"/api/exams/{exam_id}/attempts",
        headers=student_headers,
        json={"correction_mode": "final"},
    ).json()
    att2_id = att2["attempt_id"]
    assert (
        client.post(
            f"/api/attempts/{att2_id}/answers",
            headers=student_headers,
            json={"question_id": q2_id, "selected_option": "C"},
        ).status_code
        == 200
    )

    with TestingSessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Attempt)) == 2
        assert db.scalar(select(func.count()).select_from(AttemptAnswer)) == 2

    # Admin deletes the exam -> cascades cleanly to questions, attempts, and attempt_answers
    del_res = client.delete(f"/api/admin/exams/{exam_id}", headers=admin_headers)
    assert del_res.status_code == 204

    with TestingSessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Attempt)) == 0
        assert db.scalar(select(func.count()).select_from(AttemptAnswer)) == 0

    assert client.get(f"/api/attempts/{att1_id}", headers=student_headers).status_code == 404
    assert client.get(f"/api/attempts/{att2_id}", headers=student_headers).status_code == 404


def test_admin_can_preview_and_take_student_simulations_without_key_leakage(test_ctx):
    client, _ = test_ctx
    admin_headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)

    exam_id, _ = _upload_and_optionally_publish_exam(client, admin_headers, publish=True)

    # Admin can list published exams on student route (LLD §5.3)
    exams_res = client.get("/api/exams", headers=admin_headers)
    assert exams_res.status_code == 200
    assert len(exams_res.json()) == 1

    # Admin starts a simulation attempt; correct_option still follows strict attempt rules
    start_res = client.post(
        f"/api/exams/{exam_id}/attempts",
        headers=admin_headers,
        json={"correction_mode": "final"},
    )
    assert start_res.status_code == 201
    attempt_id = start_res.json()["attempt_id"]
    questions = start_res.json()["questions"]
    for q in questions:
        assert "correct_option" not in q

    ans_res = client.post(
        f"/api/attempts/{attempt_id}/answers",
        headers=admin_headers,
        json={"question_id": questions[0]["id"], "selected_option": "B"},
    )
    assert ans_res.status_code == 200
    assert "correct_option" not in ans_res.json()

    finish_res = client.post(f"/api/attempts/{attempt_id}/finish", headers=admin_headers)
    assert finish_res.status_code == 200
    assert finish_res.json()["correct_count"] == 1
