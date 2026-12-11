from collections import Counter
from dataclasses import dataclass, field
import re
import time

import pymupdf as fitz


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
_AREA_LIVRE_RE = re.compile(r"^\s*[áa]rea\s+livre\s*$", re.IGNORECASE)
_NOISE_LINE_RE = re.compile(
    r"^\s*(?:[áa]rea\s+livre|rascunho|logo|\d+\s+mat[ée]ria|\*[A-Z0-9]+\*)\s*$",
    re.IGNORECASE,
)
_HARD_BREAK_PREFIX_RE = re.compile(
    r"^\s*(?:I{1,3}V?\.|V\.|PORQUE\b|TEXTO\s+\d+|Dispon[íi]vel\s+em:|Acesso\s+em:|Fonte:|Adaptado|\(?[A-E]\)?[\.\)\t])",
    re.IGNORECASE,
)
_ALT_STRICT_RE = re.compile(r"^\s*(?:\(([A-E])\)|([A-E])[\.\)]|([A-E])\t|([A-E])\s{2,})\s*(.*)$")
_ALT_STANDALONE_RE = re.compile(r"^\s*\(?([A-E])\)?\s*$")
_ALT_LOOSE_RE = re.compile(r"^\s*([A-E])\s+(.+)$")

_MONO_FONT_KEYWORDS = ("cour", "mono", "consol", "code", "lucon", "fixed", "inconsol")


def _is_mono_font(font_name: str) -> bool:
    low = font_name.lower()
    return any(k in low for k in _MONO_FONT_KEYWORDS)


def _normalize_span_text(text: str) -> str:
    return text.replace("\ufb01", "fi").replace("\ufb02", "fl").replace("\u00a0", " ")


def _extract_formatted_block(block_dict: dict) -> tuple[str, bool]:
    """
    Reconstructs a PyMuPDF text block dict into clean text, detecting monospace code lines
    and preserving indentation for code while joining soft-wrapped prose lines.
    Returns (formatted_text, is_code_block).
    """
    lines_info: list[tuple[str, float, bool]] = []  # (text, x0, is_mono)

    for line in block_dict.get("lines", []):
        spans = line.get("spans", [])
        if not spans:
            continue

        parts: list[str] = []
        mono_chars = 0
        total_chars = 0
        line_x0 = float(line["bbox"][0])

        for span in spans:
            raw = _normalize_span_text(span.get("text", ""))
            if not raw:
                continue
            parts.append(raw)
            non_ws = sum(1 for ch in raw if not ch.isspace())
            total_chars += non_ws
            if _is_mono_font(span.get("font", "")):
                mono_chars += non_ws

        line_text = "".join(parts).rstrip()
        if not line_text.strip():
            continue

        is_mono = total_chars > 0 and (mono_chars / total_chars) >= 0.6
        lines_info.append((line_text, line_x0, is_mono))

    if not lines_info:
        return "", False

    mono_line_count = sum(1 for _t, _x, m in lines_info if m)
    has_alt_markers = any(_parse_alternative_line(t)[2] == 2 for t, _x, _m in lines_info)
    is_code_block = not has_alt_markers and mono_line_count >= max(1, len(lines_info) * 0.6)

    if is_code_block:
        min_x = min(x for _t, x, _m in lines_info)
        code_lines: list[str] = []
        for text, x0, _m in lines_info:
            indent_spaces = max(0, int(round((x0 - min_x) / 5.5)))
            cleaned_line = text.replace("\t", "    ").lstrip()
            code_lines.append((" " * indent_spaces) + cleaned_line)
        return "\n".join(code_lines), True

    # Prose block: join soft-wrapped lines while preserving hard breaks & alternative prefixes
    out_lines: list[str] = []
    for text, _x0, is_mono in lines_info:
        is_alt_line = _parse_alternative_line(text)[0] is not None
        if is_mono and not is_alt_line:
            out_lines.append(f"`{text.strip()}`")
            continue

        if not out_lines:
            out_lines.append(text)
            continue

        prev = out_lines[-1]
        prev_is_heading = bool(
            _QUESTION_OBJECTIVE_RE.match(prev)
            or _QUESTION_DISCURSIVE_RE.match(prev)
            or _PERCEPTION_SURVEY_RE.search(prev)
        )

        if prev_is_heading or is_alt_line or _HARD_BREAK_PREFIX_RE.match(text):
            out_lines.append(text)
        elif prev.endswith("-") and len(prev) >= 2 and prev[-2].isalpha() and text[0].islower():
            # Rejoin hyphenated word wrap
            out_lines[-1] = prev[:-1] + text.lstrip()
        else:
            out_lines[-1] = prev.rstrip() + " " + text.lstrip()

    return "\n".join(out_lines), False


def _clean_final_text(text: str) -> str:
    # Preserve fenced code blocks untouched while cleaning prose outside them
    parts = re.split(r"(```[\s\S]*?```)", text)
    cleaned_parts: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            cleaned_parts.append(part.strip())
        else:
            p = part.replace("\t", " ")
            p = re.sub(r"[ ]{2,}", " ", p)
            p = re.sub(r"\n{3,}", "\n\n", p)
            cleaned_parts.append(p.strip())
    return "\n\n".join(p for p in cleaned_parts if p).strip()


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


def _join_chunks_with_code_fences(chunks: list[tuple[str, bool]]) -> str:
    """Joins (text, is_code) chunks, grouping consecutive code chunks inside ``` fences."""
    out: list[str] = []
    code_buf: list[str] = []

    def flush_code():
        if code_buf:
            out.append("```\n" + "\n".join(code_buf) + "\n```")
            code_buf.clear()

    for text, is_code in chunks:
        if not text.strip():
            continue
        if is_code:
            code_buf.append(text)
        else:
            flush_code()
            out.append(text)

    flush_code()
    return "\n\n".join(out)


def _split_statement_and_options(chunks: list[tuple[str, bool]]) -> tuple[str, dict[str, str], bool, str | None]:
    joined = _join_chunks_with_code_fences(chunks)
    raw_lines = [line for line in joined.splitlines() if not _NOISE_LINE_RE.match(line)]
    if not any(line.strip() for line in raw_lines):
        return "", {k: "" for k in "ABCDE"}, True, "Texto da questão vazio após extração."

    # Track whether each line is inside a fenced code block so code lines aren't mistaken for options
    in_fence = False
    candidates: dict[str, list[tuple[int, str, int]]] = {k: [] for k in "ABCDE"}
    for idx, line in enumerate(raw_lines):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not line.strip():
            continue
        letter, rest, conf = _parse_alternative_line(line)
        if letter:
            candidates[letter].append((idx, rest, conf))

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

    try:
        pix = fitz.Pixmap(doc, xref)
        if pix.n - pix.alpha >= 4:
            pix = fitz.Pixmap(fitz.csRGB, pix)
        return pix.tobytes("png"), "png"
    except Exception:
        return None


def _rect_contains_center(container: fitz.Rect, inner: fitz.Rect) -> bool:
    cx = (inner.x0 + inner.x1) / 2.0
    cy = (inner.y0 + inner.y1) / 2.0
    return container.x0 <= cx <= container.x1 and container.y0 <= cy <= container.y1


def extract_exam_from_pdf(pdf_bytes: bytes) -> ExtractionResult:
    """
    Validates that pdf_bytes is a text-selectable PDF and extracts objective ENADE questions
    (formatted Markdown statement, options A-E, embedded images, and cropped vector tables/diagrams).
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

        # 1. Validate selectable text layer (PB03) and gather structured blocks + vector clusters
        total_alnum = 0
        pages_with_text = 0
        # block entry: (x0, y0, x1, y1, text, is_code, col)
        page_blocks: list[tuple[float, float, list[tuple[float, float, float, float, str, bool, int | None]]]] = []
        page_vector_crops: list[list[fitz.Rect]] = []
        xref_page_counts: Counter[int] = Counter()

        for page in doc:
            width = float(page.rect.width)
            height = float(page.rect.height)
            mid_x = width / 2.0

            # Track embedded image rects so vector crops don't duplicate raster images
            embedded_rects: list[fitz.Rect] = []
            seen_xrefs: set[int] = set()
            for img in page.get_images(full=True):
                xref = img[0]
                if xref not in seen_xrefs:
                    xref_page_counts[xref] += 1
                    seen_xrefs.add(xref)
                for r in page.get_image_rects(xref):
                    if r.width >= 50 and r.height >= 50:
                        embedded_rects.append(r)

            # Detect vector tables / circuits / charts via PyMuPDF's fast C++ cluster_drawings()
            raw_clusters = page.cluster_drawings()
            valid_clusters: list[fitz.Rect] = []
            for r in raw_clusters:
                if r.y0 <= 55 or r.y1 >= height - 50:
                    continue
                if r.width < 65 or r.height < 40:
                    continue
                if r.width > width * 0.94 and r.height > height * 0.8:
                    continue  # skip full-page border frames
                # Skip if largely overlaps an already embedded raster image
                if any(
                    (r & er).get_area() > 0.5 * min(r.get_area(), er.get_area())
                    for er in embedded_rects
                    if r.intersects(er)
                ):
                    continue
                # Skip empty "Área livre" boxes or question heading banners
                clip_txt = page.get_text("text", clip=r).strip()
                if clip_txt and (_AREA_LIVRE_RE.match(clip_txt) or _QUESTION_OBJECTIVE_RE.match(clip_txt)):
                    continue
                if not clip_txt and r.height < 60:
                    continue
                # Expand slightly so adjacent diagram labels (e.g. circuit pins A/B/C/D/Y) are included
                padded = fitz.Rect(
                    max(10.0, r.x0 - 6.0),
                    max(52.0, r.y0 - 6.0),
                    min(width - 10.0, r.x1 + 8.0),
                    min(height - 46.0, r.y1 + 6.0),
                )
                valid_clusters.append(padded)

            page_vector_crops.append(valid_clusters)

            page_dict = page.get_text("dict")
            text_blocks: list[tuple[float, float, float, float, str, bool]] = []
            page_alnum = 0

            for blk in page_dict.get("blocks", []):
                if blk.get("type") != 0:
                    continue
                x0, y0, x1, y1 = (float(v) for v in blk["bbox"])
                formatted, is_code = _extract_formatted_block(blk)
                if not formatted.strip():
                    continue

                page_alnum += sum(ch.isalnum() for ch in formatted)

                # Skip top barcode/margin and bottom footer
                if y1 <= 52 or y0 >= height - 45:
                    continue

                # If this block is a standalone option letter (A-E) at the left margin next to a cropped
                # diagram cluster, label it clearly BEFORE crop suppression so diagram options aren't lost.
                m_standalone_opt = _ALT_STANDALONE_RE.match(formatted.strip())
                if m_standalone_opt and not is_code and x0 < 65.0:
                    letter = m_standalone_opt.group(1)
                    blk_cy = (y0 + y1) / 2.0
                    has_adjacent_crop = any(
                        crop.x0 >= x0 and crop.y0 <= blk_cy <= crop.y1 for crop in valid_clusters
                    )
                    if has_adjacent_crop:
                        formatted = f"{letter}) [Ver imagem da alternativa {letter}]"

                # Suppress garbled cell/pin text that sits inside a cropped vector table/diagram
                blk_rect = fitz.Rect(x0, y0, x1, y1)
                is_structural_heading = bool(
                    _QUESTION_OBJECTIVE_RE.match(formatted)
                    or _QUESTION_DISCURSIVE_RE.match(formatted)
                    or _PERCEPTION_SURVEY_RE.search(formatted)
                )
                has_options = any(_ALT_STRICT_RE.match(ln) for ln in formatted.splitlines())
                if (
                    not is_structural_heading
                    and not has_options
                    and not is_code
                    and any(_rect_contains_center(crop, blk_rect) for crop in valid_clusters)
                ):
                    continue

                text_blocks.append((x0, y0, x1, y1, formatted, is_code))

            total_alnum += page_alnum
            if page_alnum >= 30:
                pages_with_text += 1

            # Detect 2-column question pages (e.g. two QUESTÃO headings side-by-side)
            has_right_question = any(
                b[0] >= mid_x - 15 and (_QUESTION_OBJECTIVE_RE.match(b[4]) or _QUESTION_DISCURSIVE_RE.match(b[4]))
                for b in text_blocks
            )

            ordered: list[tuple[float, float, float, float, str, bool, int | None]] = []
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

        if total_alnum < 100 or pages_with_text == 0:
            raise InvalidPDFError(
                "O PDF enviado não contém camada de texto selecionável (arquivo possivelmente escaneado)."
            )

        # 2. Segment objective questions (PB04) and record spatial spans
        raw_questions: list[dict] = []
        current_q: dict | None = None
        in_discursive = False
        stop_scanning = False

        for page_idx, (_width, _height, blocks) in enumerate(page_blocks):
            if stop_scanning:
                break

            for _x0, y0, _x1, _y1, text, is_code, col in blocks:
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
                        "chunks": [("\n".join(rest_lines), False)] if rest_lines else [],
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

                current_q["chunks"].append((text, is_code))

        if not raw_questions:
            raise InvalidPDFError(
                "Nenhuma questão objetiva no padrão ENADE (ex.: 'QUESTÃO 01') foi encontrada neste PDF."
            )

        # 3. Associate embedded raster images + cropped vector diagrams/tables to owning questions
        def find_owner(page_idx: int, rect: fitz.Rect, page_width: float) -> dict | None:
            page_questions = [
                q for q in raw_questions if q["start_page"] <= page_idx <= q["end_page"]
            ]
            if not page_questions:
                return None
            mid_x = page_width / 2.0
            x_center = (rect.x0 + rect.x1) / 2.0
            y_center = (rect.y0 + rect.y1) / 2.0
            rect_col = 0 if x_center < mid_x else 1

            for q in page_questions:
                if q["col"] is not None and q["col"] != rect_col:
                    continue
                min_y = q["start_y"] if q["start_page"] == page_idx else -1.0
                max_y = q["end_y"] if q["end_page"] == page_idx else 10_000.0
                if min_y <= y_center <= max_y:
                    return q
            return None

        for page_idx, page in enumerate(doc):
            page_width = float(page.rect.width)

            # 3a. Embedded raster images
            for img in page.get_images(full=True):
                xref = img[0]
                if xref_page_counts[xref] >= 3:
                    continue
                rects = page.get_image_rects(xref)
                if not rects:
                    continue
                rect = rects[0]
                if rect.width < 50 or rect.height < 50:
                    continue

                owner = find_owner(page_idx, rect, page_width)
                if owner is not None:
                    extracted = _extract_image_bytes(doc, xref)
                    if extracted is not None:
                        img_bytes, ext = extracted
                        owner["images"].append(
                            ExtractedImage(content=img_bytes, ext=ext, page_index=page_idx)
                        )

            # 3b. Vector tables / circuits / charts rendered as crisp 180-DPI PNG crops
            for crop_rect in page_vector_crops[page_idx]:
                owner = find_owner(page_idx, crop_rect, page_width)
                if owner is not None:
                    pix = page.get_pixmap(clip=crop_rect, dpi=180)
                    owner["images"].append(
                        ExtractedImage(content=pix.tobytes("png"), ext="png", page_index=page_idx)
                    )

        # 4. Split each question into formatted statement + options A-E
        questions: list[ExtractedQuestion] = []
        warnings_count = 0
        for q in raw_questions:
            statement, options, has_warnings, warning_message = _split_statement_and_options(q["chunks"])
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
