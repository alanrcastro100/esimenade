from pathlib import Path

import pymupdf as fitz
import pytest

from app.services.pdf_extractor import InvalidPDFError, extract_exam_from_pdf


SAMPLES_DIR = Path(__file__).resolve().parents[2] / "docs" / "exemplo_provas"


def _make_scanned_pdf_bytes() -> bytes:
    """Creates a valid PDF with only a raster image and no selectable text layer."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    # Create a tiny solid blue PNG in memory via Pixmap
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 100, 100), 0)
    pix.clear_with(200)
    page.insert_image(fitz.Rect(50, 50, 300, 300), pixmap=pix)
    data = doc.tobytes()
    doc.close()
    return data


def test_rejects_non_pdf_bytes():
    with pytest.raises(InvalidPDFError):
        extract_exam_from_pdf(b"not a pdf file")


def test_rejects_scanned_pdf_without_text_layer():
    scanned = _make_scanned_pdf_bytes()
    with pytest.raises(InvalidPDFError, match="texto selecionável"):
        extract_exam_from_pdf(scanned)


@pytest.mark.parametrize(
    "filename",
    [
        "2023_PV_engenharia_da_computacao.pdf",
        "2023_PV_nutricao.pdf",
        "ENGENHARIA_COMPUTACAO.pdf",
    ],
)
def test_extracts_real_enade_pdfs_accurately_and_under_5s(filename: str):
    pdf_path = SAMPLES_DIR / filename
    assert pdf_path.exists(), f"PDF de amostra não encontrado: {pdf_path}"

    result = extract_exam_from_pdf(pdf_path.read_bytes())

    # PB04: conclusão em menos de 5 segundos para provas de até 40 questões
    assert result.extraction_time_ms < 5000, (
        f"{filename} demorou {result.extraction_time_ms}ms (limite: 5000ms)"
    )

    # Provas do ENADE possuem 35 questões objetivas (8 Formação Geral + 27 Componente Específico)
    assert len(result.questions) >= 30, (
        f"{filename} extraiu apenas {len(result.questions)} questões"
    )

    clean_questions = [
        q
        for q in result.questions
        if not q.has_warnings
        and q.statement
        and q.option_a
        and q.option_b
        and q.option_c
        and q.option_d
        and q.option_e
    ]
    accuracy = len(clean_questions) / len(result.questions)

    # PB04: pelo menos 95% de precisão na segmentação de questões puramente textuais
    assert accuracy >= 0.95, (
        f"{filename}: precisão {accuracy:.1%} ({len(clean_questions)}/{len(result.questions)}), "
        f"avisos={[ (q.number, q.warning_message) for q in result.questions if q.has_warnings ]}"
    )
