from pathlib import Path

from fastapi.testclient import TestClient
import pymupdf as fitz
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.services import exam_service
from app.services.seed import seed_default_users


SAMPLES_DIR = Path(__file__).resolve().parents[2] / "docs" / "exemplo_provas"


def _make_sample_text_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    text = (
        "QUESTÃO 01\n"
        "Qual estrutura de dados segue o princípio FIFO?\n"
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
        "E) ICMP\n"
    )
    page.insert_text((50, 100), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _make_scanned_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 80, 80), 0)
    pix.clear_with(180)
    page.insert_image(fitz.Rect(50, 50, 250, 250), pixmap=pix)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_student_cannot_upload_or_list_admin_exams(client: TestClient):
    headers = _login_headers(client, settings.seed_student_email, settings.seed_student_password)
    assert client.get("/api/admin/exams", headers=headers).status_code == 403
    res = client.post(
        "/api/admin/exams/upload",
        headers=headers,
        data={"title": "ENADE 2023", "year": "2023"},
        files={"file": ("prova.pdf", _make_sample_text_pdf(), "application/pdf")},
    )
    assert res.status_code == 403


def test_rejects_scanned_pdf_and_non_pdf(client: TestClient):
    headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)

    bad_ext = client.post(
        "/api/admin/exams/upload",
        headers=headers,
        data={"title": "Arquivo Inválido", "year": "2023"},
        files={"file": ("prova.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 422

    scanned = client.post(
        "/api/admin/exams/upload",
        headers=headers,
        data={"title": "Prova Escaneada", "year": "2023"},
        files={"file": ("scan.pdf", _make_scanned_pdf(), "application/pdf")},
    )
    assert scanned.status_code == 422
    assert "texto selecionável" in scanned.json()["detail"]


def test_full_admin_upload_review_gabarito_and_publish_flow(client: TestClient):
    headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)

    # PB03 + PB04: upload e extração automática
    upload = client.post(
        "/api/admin/exams/upload",
        headers=headers,
        data={"title": "ENADE Teste", "year": "2023"},
        files={"file": ("enade_teste.pdf", _make_sample_text_pdf(), "application/pdf")},
    )
    assert upload.status_code == 201
    up_data = upload.json()
    exam_id = up_data["exam"]["id"]
    assert up_data["exam"]["status"] == "draft"
    assert up_data["exam"]["question_count"] == 2
    assert up_data["exam"]["answered_key_count"] == 0

    # PB05: impedir liberação antes de 100% do gabarito estar homologado
    pub_blocked = client.post(f"/api/admin/exams/{exam_id}/publish", headers=headers)
    assert pub_blocked.status_code == 422
    assert "gabarito homologado" in pub_blocked.json()["detail"]

    # Buscar detalhe para revisão
    detail = client.get(f"/api/admin/exams/{exam_id}", headers=headers)
    assert detail.status_code == 200
    questions = detail.json()["questions"]
    assert len(questions) == 2

    # Editar enunciado/alternativa e cadastrar gabarito da questão 1
    q1 = questions[0]
    q2 = questions[1]
    edit_q1 = client.patch(
        f"/api/admin/questions/{q1['id']}",
        headers=headers,
        json={
            "statement": "Qual estrutura de dados segue FIFO (First-In, First-Out)?",
            "option_b": "Fila (Queue)",
            "correct_option": "B",
        },
    )
    assert edit_q1.status_code == 200
    assert edit_q1.json()["correct_option"] == "B"
    assert edit_q1.json()["option_b"] == "Fila (Queue)"

    # Ainda bloqueada com apenas 1/2 gabaritadas
    assert client.post(f"/api/admin/exams/{exam_id}/publish", headers=headers).status_code == 422

    # Cadastrar gabarito da questão 2
    edit_q2 = client.patch(
        f"/api/admin/questions/{q2['id']}",
        headers=headers,
        json={"correct_option": "C"},
    )
    assert edit_q2.status_code == 200

    # Agora 100% homologada -> libera prova!
    pub_ok = client.post(f"/api/admin/exams/{exam_id}/publish", headers=headers)
    assert pub_ok.status_code == 200
    assert pub_ok.json()["status"] == "published"

    # Despublicar e excluir questão/prova
    unpub = client.post(f"/api/admin/exams/{exam_id}/unpublish", headers=headers)
    assert unpub.status_code == 200
    assert unpub.json()["status"] == "draft"

    del_q = client.delete(f"/api/admin/questions/{q2['id']}", headers=headers)
    assert del_q.status_code == 204

    del_exam = client.delete(f"/api/admin/exams/{exam_id}", headers=headers)
    assert del_exam.status_code == 204
    assert client.get(f"/api/admin/exams/{exam_id}", headers=headers).status_code == 404


def test_real_enade_pdf_upload_saves_images(client: TestClient):
    headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)
    pdf_path = SAMPLES_DIR / "2023_PV_engenharia_da_computacao.pdf"
    res = client.post(
        "/api/admin/exams/upload",
        headers=headers,
        data={"title": "ENADE 2023 - Engenharia de Computação", "year": "2023"},
        files={"file": (pdf_path.name, pdf_path.read_bytes(), "application/pdf")},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["exam"]["question_count"] == 38
    assert body["extraction_time_ms"] < 5000
    assert body["extracted_images_count"] >= 1


def test_published_exam_reverts_to_draft_on_invalid_edit_clear_key_or_empty_questions(client: TestClient):
    headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)

    upload = client.post(
        "/api/admin/exams/upload",
        headers=headers,
        data={"title": "ENADE Original", "year": "2022"},
        files={"file": ("enade_p1.pdf", _make_sample_text_pdf(), "application/pdf")},
    )
    assert upload.status_code == 201
    exam_id = upload.json()["exam"]["id"]

    # Update exam metadata (title & year)
    updated_meta = client.patch(
        f"/api/admin/exams/{exam_id}",
        headers=headers,
        json={"title": "ENADE Editado", "year": 2024},
    )
    assert updated_meta.status_code == 200
    assert updated_meta.json()["title"] == "ENADE Editado"
    assert updated_meta.json()["year"] == 2024

    questions = client.get(f"/api/admin/exams/{exam_id}", headers=headers).json()["questions"]
    q1_id, q2_id = questions[0]["id"], questions[1]["id"]

    # Key both questions and publish
    assert client.patch(f"/api/admin/questions/{q1_id}", headers=headers, json={"correct_option": "B"}).status_code == 200
    assert client.patch(f"/api/admin/questions/{q2_id}", headers=headers, json={"correct_option": "C"}).status_code == 200
    assert client.post(f"/api/admin/exams/{exam_id}/publish", headers=headers).json()["status"] == "published"

    # 1. Introducing a warning (emptying an option) auto-reverts published exam to draft
    warn_res = client.patch(
        f"/api/admin/questions/{q1_id}",
        headers=headers,
        json={"option_a": "   "},
    )
    assert warn_res.status_code == 200
    assert warn_res.json()["has_warnings"] is True
    assert client.get(f"/api/admin/exams/{exam_id}", headers=headers).json()["status"] == "draft"

    # Restore valid option text and re-publish
    assert client.patch(f"/api/admin/questions/{q1_id}", headers=headers, json={"option_a": "Pilha"}).status_code == 200
    assert client.post(f"/api/admin/exams/{exam_id}/publish", headers=headers).json()["status"] == "published"

    # 2. Clearing a selected answer key auto-reverts published exam to draft
    clear_res = client.patch(
        f"/api/admin/questions/{q1_id}",
        headers=headers,
        json={"clear_correct_option": True},
    )
    assert clear_res.status_code == 200
    assert clear_res.json()["correct_option"] is None
    assert client.get(f"/api/admin/exams/{exam_id}", headers=headers).json()["status"] == "draft"

    # Re-key and re-publish, then delete all questions -> auto-reverts to draft
    assert client.patch(f"/api/admin/questions/{q1_id}", headers=headers, json={"correct_option": "B"}).status_code == 200
    assert client.post(f"/api/admin/exams/{exam_id}/publish", headers=headers).json()["status"] == "published"
    assert client.delete(f"/api/admin/questions/{q1_id}", headers=headers).status_code == 204
    assert client.delete(f"/api/admin/questions/{q2_id}", headers=headers).status_code == 204
    assert client.get(f"/api/admin/exams/{exam_id}", headers=headers).json()["status"] == "draft"


def _make_pdf_with_embedded_image() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 90, 90), 0)
    pix.clear_with(200)
    page.insert_image(fitz.Rect(60, 140, 150, 230), pixmap=pix)
    page.insert_text(
        (50, 95),
        "QUESTÃO 01\n"
        "Observe atentamente o diagrama arquitetural apresentado na figura abaixo e assinale a alternativa correta sobre sistemas distribuídos.\n",
        fontsize=11,
    )
    page.insert_text(
        (50, 255),
        "A) Opção de arquitetura monolítica tradicional\n"
        "B) Opção de arquitetura orientada a eventos assíncronos\n"
        "C) Opção de topologia ponto a ponto isolada\n"
        "D) Opção de processamento exclusivamente em lote\n"
        "E) Opção de armazenamento local sem replicação\n",
        fontsize=11,
    )
    data = doc.tobytes()
    doc.close()
    return data


def test_delete_question_image_removes_db_record_and_disk_file(client: TestClient):
    headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)

    upload = client.post(
        "/api/admin/exams/upload",
        headers=headers,
        data={"title": "Prova com Imagem", "year": "2023"},
        files={"file": ("prova_img.pdf", _make_pdf_with_embedded_image(), "application/pdf")},
    )
    assert upload.status_code == 201
    exam_id = upload.json()["exam"]["id"]
    assert upload.json()["extracted_images_count"] >= 1

    detail = client.get(f"/api/admin/exams/{exam_id}", headers=headers)
    assert detail.status_code == 200
    question = detail.json()["questions"][0]
    assert len(question["images"]) >= 1

    img = question["images"][0]
    rel_file_path = img["url"].removeprefix("/media/")
    disk_file = exam_service.IMAGES_DIR.parent / rel_file_path
    assert disk_file.exists(), f"Expected extracted image on disk at {disk_file}"

    del_res = client.delete(
        f"/api/admin/questions/{question['id']}/images/{img['id']}",
        headers=headers,
    )
    assert del_res.status_code == 204
    assert not disk_file.exists(), "Image file should be deleted from disk"

    refreshed = client.get(f"/api/admin/exams/{exam_id}", headers=headers).json()["questions"][0]
    image_ids = [i["id"] for i in refreshed["images"]]
    assert img["id"] not in image_ids

    # Deleting the same image again returns 404
    assert (
        client.delete(
            f"/api/admin/questions/{question['id']}/images/{img['id']}",
            headers=headers,
        ).status_code
        == 404
    )


def test_rejects_oversized_pdf_upload(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    headers = _login_headers(client, settings.seed_admin_email, settings.seed_admin_password)
    monkeypatch.setattr(settings, "max_upload_size_mb", 0)

    oversized = client.post(
        "/api/admin/exams/upload",
        headers=headers,
        data={"title": "PDF Grande", "year": "2023"},
        files={"file": ("grande.pdf", _make_sample_text_pdf(), "application/pdf")},
    )
    assert oversized.status_code == 413
