from collections import Counter
from dataclasses import dataclass, field
import re
import time

import fitz


class InvalidPDFError(ValueError):
    """Raised when an uploaded file is not a valid text-selectable PDF."""


@dataclass
class ExtractedImage:
    content: bytes
    ext: str
    page_index: int


@dataclass
class ExtractedQuestion:
    number: int
    statement: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    option_e: str
    has_warnings: bool = False
    warning_message: str | None = None
    images: list[ExtractedImage] = field(default_factory=list)


@dataclass
class ExtractionResult:
    questions: list[ExtractedQuestion]
    page_count: int
    extraction_time_ms: int
    warnings_count: int


_QUESTION_DISCURSIVE_RE = re.compile(r"^\s*quest[ãa]o\s+discursiva\s+\d+\b", re.IGNORECASE)
_QUESTION_OBJECTIVE_RE = re.compile(r"^\s*quest[ãa]o\s+(\d+)\b", re.IGNORECASE)
_PERCEPTION_SURVEY_RE = re.compile(r"question[áa]rio\s+de\s+percep[çc][ãa]o", re.IGNORECASE)
_NOISE_LINE_RE = re.compile(
    r"^\s*(?:[áa]rea\s+livre|rascunho|logo|\d+\s+mat[ée]ria|\*[A-Z0-9]+\*)\s*$",
    re.IGNORECASE,
)
_ALT_STRICT_RE = re.compile(r"^\s*(?:\(([A-E])\)|([A-E])[\.\)]|([A-E])\t|([A-E])\s{2,})\s*(.*)$")
_ALT_STANDALONE_RE = re.compile(r"^\s*\(?([A-E])\)?\s*$")
_ALT_LOOSE_RE = re.compile(r"^\s*([A-E])\s+(.+)$")


def _normalize_text(text: str) -> str:
    text = text.replace("\ufb01", "fi").replace("\ufb02", "fl").replace("\u00a0", " ")
    # Remove excessive trailing spaces per line while preserving tabs for alternative detection
    lines = [line.rstrip() for line in text.splitlines()]
    return "\n".join(lines)


def _clean_final_text(text: str) -> str:
    text = text.replace("\t", " ")
    text = re.sub(r"[ ]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _parse_alternative_line(line: str) -> tuple[str | None, str, int]:
    """
    Returns (letter, rest_text, confidence):
      confidence 2: explicit delimiter (tab, 'A)', 'A.', '(A)', or 2+ spaces) or standalone letter
      confidence 1: single space after A-E (can match Portuguese articles like 'A respeito...')
      confidence 0: not a match
    """
    m = _ALT_STRICT_RE.match(line)
    if m:
        letter = m.group(1) or m.group(2) or m.group(3) or m.group(4)
        return letter, m.group(5).strip(), 2

    m = _ALT_STANDALONE_RE.match(line)
    if m:
        return m.group(1), "", 2

    m = _ALT_LOOSE_RE.match(line)
    if m:
        return m.group(1), m.group(2).strip(), 1

    return None, "", 0


def _split_statement_and_options(raw_text: str) -> tuple[str, dict[str, str], bool, str | None]:
    raw_lines = [line for line in raw_text.splitlines() if line.strip() and not _NOISE_LINE_RE.match(line)]
    if not raw_lines:
        return "", {k: "" for k in "ABCDE"}, True, "Texto da questão vazio após extração."

    candidates: dict[str, list[tuple[int, str, int]]] = {k: [] for k in "ABCDE"}
    for idx, line in enumerate(raw_lines):
        letter, rest, conf = _parse_alternative_line(line)
        if letter:
            candidates[letter].append((idx, rest, conf))

    # Search for the best strictly increasing sequence A < B < C < D < E
    # Prefer higher total confidence, and on ties prefer the sequence closest to the end (avoids 'A respeito...' in stem)
    best_seq: tuple[tuple[int, str, int], ...] | None = None
    best_score: tuple[int, int] = (-1, -1)

    for a in candidates["A"]:
        for b in candidates["B"]:
            if b[0] <= a[0]:
                continue
            for c in candidates["C"]:
                if c[0] <= b[0]:
                    continue
                for d in candidates["D"]:
                    if d[0] <= c[0]:
                        continue
                    for e in candidates["E"]:
                        if e[0] <= d[0]:
                            continue
                        total_conf = a[2] + b[2] + c[2] + d[2] + e[2]
                        # Prefer higher confidence, then later A index (closest to options block)
                        score = (total_conf, a[0])
                        if score > best_score:
                            best_score = score
                            best_seq = (a, b, c, d, e)

    if best_seq is None:
        return (
            _clean_final_text("\n".join(raw_lines)),
            {k: "" for k in "ABCDE"},
            True,
            "Não foi possível identificar todas as alternativas (A a E) automaticamente.",
        )

    letters = "ABCDE"
    indices = [item[0] for item in best_seq]
    statement = _clean_final_text("\n".join(raw_lines[: indices[0]]))

    options: dict[str, str] = {}
    for pos, letter in enumerate(letters):
        start_idx = indices[pos]
        end_idx = indices[pos + 1] if pos + 1 < 5 else len(raw_lines)
        first_part = best_seq[pos][1]
        continuation = raw_lines[start_idx + 1 : end_idx]
        parts = ([first_part] if first_part else []) + continuation
        options[letter] = _clean_final_text("\n".join(parts))

    missing = [k for k in letters if not options[k]]
    if not statement or missing:
        msg_parts = []
        if not statement:
            msg_parts.append("enunciado vazio")
        if missing:
            msg_parts.append(f"alternativa(s) {', '.join(missing)} vazia(s)")
        return statement, options, True, f"Revisar extração: {'; '.join(msg_parts)}."

    return statement, options, False, None


def _extract_image_bytes(doc: fitz.Document, xref: int) -> tuple[bytes, str] | None:
    try:
        info = doc.extract_image(xref)
    except Exception:
        return None
    if not info or not info.get("image"):
        return None

    ext = str(info.get("ext", "png")).lower()
    if ext in {"png", "jpg", "jpeg", "webp"}:
        return info["image"], "jpg" if ext == "jpeg" else ext

    # Convert uncommon/CMYK formats to PNG via Pixmap
    try:
        pix = fitz.Pixmap(doc, xref)
        if pix.n - pix.alpha >= 4:
            pix = fitz.Pixmap(fitz.csRGB, pix)
        return pix.tobytes("png"), "png"
    except Exception:
        return None


def extract_exam_from_pdf(pdf_bytes: bytes) -> ExtractionResult:
    """
    Validates that pdf_bytes is a text-selectable PDF and extracts objective ENADE questions
    (statement, options A-E, and embedded images).
    """
    t0 = time.perf_counter()

    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF-"):
        raise InvalidPDFError("O arquivo enviado não é um PDF válido.")

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise InvalidPDFError("Não foi possível abrir o arquivo PDF.") from exc

    try:
        page_count = len(doc)
        if page_count == 0:
            raise InvalidPDFError("O arquivo PDF não possui páginas.")

        # 1. Validate selectable text layer (PB03)
        total_alnum = 0
        pages_with_text = 0
        # Each entry: (width, height, ordered_blocks) where block = (x0, y0, x1, y1, text, col)
        page_blocks: list[tuple[float, float, list[tuple[float, float, float, float, str, int | None]]]] = []
        xref_page_counts: Counter[int] = Counter()

        for page in doc:
            width = float(page.rect.width)
            height = float(page.rect.height)
            mid_x = width / 2.0
            raw_blocks = page.get_text("blocks")
            text_blocks: list[tuple[float, float, float, float, str]] = []
            page_alnum = 0

            for blk in raw_blocks:
                x0, y0, x1, y1, text, _blk_no, blk_type = blk
                if blk_type != 0:
                    continue
                cleaned = _normalize_text(text)
                if not cleaned.strip():
                    continue
                page_alnum += sum(ch.isalnum() for ch in cleaned)

                # Skip top barcode/margin and bottom footer
                if y1 <= 52 or y0 >= height - 45:
                    continue
                text_blocks.append((float(x0), float(y0), float(x1), float(y1), cleaned))

            total_alnum += page_alnum
            if page_alnum >= 30:
                pages_with_text += 1

            # Detect 2-column question pages (e.g. two QUESTÃO headings side-by-side)
            has_right_question = any(
                b[0] >= mid_x - 15 and (_QUESTION_OBJECTIVE_RE.match(b[4]) or _QUESTION_DISCURSIVE_RE.match(b[4]))
                for b in text_blocks
            )

            ordered: list[tuple[float, float, float, float, str, int | None]] = []
            if has_right_question:
                full_width = [b for b in text_blocks if b[0] < mid_x - 20 and b[2] > mid_x + 20]
                left_col = [b for b in text_blocks if b not in full_width and ((b[0] + b[2]) / 2.0) < mid_x]
                right_col = [b for b in text_blocks if b not in full_width and ((b[0] + b[2]) / 2.0) >= mid_x]

                full_width.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))
                left_col.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))
                right_col.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))

                ordered.extend((*b, None) for b in full_width)
                ordered.extend((*b, 0) for b in left_col)
                ordered.extend((*b, 1) for b in right_col)
            else:
                text_blocks.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))
                ordered.extend((*b, None) for b in text_blocks)

            page_blocks.append((width, height, ordered))

            seen_xrefs: set[int] = set()
            for img in page.get_images(full=True):
                xref = img[0]
                if xref not in seen_xrefs:
                    xref_page_counts[xref] += 1
                    seen_xrefs.add(xref)

        if total_alnum < 100 or pages_with_text == 0:
            raise InvalidPDFError(
                "O PDF enviado não contém camada de texto selecionável (arquivo possivelmente escaneado)."
            )

        # 2. Segment objective questions (PB04) and record spatial spans for image association
        raw_questions: list[dict] = []
        current_q: dict | None = None
        in_discursive = False
        stop_scanning = False

        for page_idx, (_width, _height, blocks) in enumerate(page_blocks):
            if stop_scanning:
                break

            for _x0, y0, _x1, _y1, text, col in blocks:
                if _PERCEPTION_SURVEY_RE.search(text):
                    if current_q is not None:
                        current_q["end_page"] = page_idx
                        current_q["end_y"] = y0
                        current_q = None
                    stop_scanning = True
                    break

                if _QUESTION_DISCURSIVE_RE.match(text):
                    if current_q is not None:
                        current_q["end_page"] = page_idx
                        current_q["end_y"] = y0
                        current_q = None
                    in_discursive = True
                    continue

                m_obj = _QUESTION_OBJECTIVE_RE.match(text)
                if m_obj:
                    if current_q is not None:
                        current_q["end_page"] = page_idx
                        current_q["end_y"] = y0 if current_q["col"] == col else 10_000.0
                    in_discursive = False
                    q_num = int(m_obj.group(1))
                    rest_lines = text.splitlines()[1:]
                    current_q = {
                        "number": q_num,
                        "chunks": ["\n".join(rest_lines)] if rest_lines else [],
                        "start_page": page_idx,
                        "start_y": y0,
                        "end_page": page_count,
                        "end_y": 10_000.0,
                        "col": col,
                        "images": [],
                    }
                    raw_questions.append(current_q)
                    continue

                if in_discursive or current_q is None:
                    continue

                if _NOISE_LINE_RE.match(text.strip()):
                    continue

                current_q["chunks"].append(text)

        if not raw_questions:
            raise InvalidPDFError(
                "Nenhuma questão objetiva no padrão ENADE (ex.: 'QUESTÃO 01') foi encontrada neste PDF."
            )

        # 3. Extract and associate embedded images to their owning objective question
        for page_idx, page in enumerate(doc):
            page_questions = [
                q for q in raw_questions if q["start_page"] <= page_idx <= q["end_page"]
            ]
            if not page_questions:
                continue

            mid_x = float(page.rect.width) / 2.0
            for img in page.get_images(full=True):
                xref = img[0]
                if xref_page_counts[xref] >= 3:
                    continue  # skip repeating logos/headers
                rects = page.get_image_rects(xref)
                if not rects:
                    continue
                rect = rects[0]
                if rect.width < 50 or rect.height < 50:
                    continue  # skip tiny decorative icons

                x_center = (rect.x0 + rect.x1) / 2.0
                y_center = (rect.y0 + rect.y1) / 2.0
                img_col = 0 if x_center < mid_x else 1

                owner = None
                for q in page_questions:
                    if q["col"] is not None and q["col"] != img_col:
                        continue
                    min_y = q["start_y"] if q["start_page"] == page_idx else -1.0
                    max_y = q["end_y"] if q["end_page"] == page_idx else 10_000.0
                    if min_y <= y_center <= max_y:
                        owner = q
                        break

                if owner is not None:
                    extracted = _extract_image_bytes(doc, xref)
                    if extracted is not None:
                        img_bytes, ext = extracted
                        owner["images"].append(
                            ExtractedImage(content=img_bytes, ext=ext, page_index=page_idx)
                        )

        # 4. Split each question into statement + options A-E
        questions: list[ExtractedQuestion] = []
        warnings_count = 0
        for q in raw_questions:
            joined = "\n".join(c for c in q["chunks"] if c.strip())
            statement, options, has_warnings, warning_message = _split_statement_and_options(joined)
            if has_warnings:
                warnings_count += 1
            questions.append(
                ExtractedQuestion(
                    number=q["number"],
                    statement=statement,
                    option_a=options["A"],
                    option_b=options["B"],
                    option_c=options["C"],
                    option_d=options["D"],
                    option_e=options["E"],
                    has_warnings=has_warnings,
                    warning_message=warning_message,
                    images=q["images"],
                )
            )

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return ExtractionResult(
            questions=questions,
            page_count=page_count,
            extraction_time_ms=elapsed_ms,
            warnings_count=warnings_count,
        )
    finally:
        doc.close()
