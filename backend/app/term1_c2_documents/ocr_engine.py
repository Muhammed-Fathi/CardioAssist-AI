"""Genuine local OCR engine — worker-side only (OCR dependencies).

This module is imported **only** by the isolated OCR worker process running in
``.venv-ocr-worker`` under a separate unprivileged OS account. The backend never
imports it in production; it reaches the worker over loopback IPC. It performs
real extraction, never hardcoded autofill:

* text-layer PDFs  -> ``pdfminer.six`` deterministic per-page text extraction;
* scanned PDFs     -> ``pypdfium2`` bounded rasterization (200 DPI) + Tesseract;
* PNG / JPEG       -> ``Pillow`` bounded decode + Tesseract.

All resource limits from the accepted design are enforced here, and the
corrections round (T2-R4) tightens the ordering:

* raster dimensions are checked BEFORE rendering a PDF page (from the page
  media box at the target DPI) and BEFORE decoding an image (from the header,
  prior to ``Image.load()``), so an oversized document is rejected without ever
  allocating the decoded raster;
* extracted text over the 1 MiB aggregate cap is REJECTED, never silently
  truncated;
* text-layer PDF lines carry their real per-page provenance (page 1..N), not a
  constant page 1;
* a monotonic total deadline and per-page subprocess timeout bound processing.

No cloud service, paid API, credit or quota is used. If the native Tesseract
binary is unavailable the engine raises :class:`OcrUnavailableError` so the
caller can report ``NOT_RUN`` / ``FAILED`` rather than fabricating a result.
"""

from __future__ import annotations

import io
import math
import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import pdfminer
import pypdfium2 as pdfium
from pdfminer.high_level import extract_text as _pdfminer_extract_text
from PIL import Image

from . import constants as C
from .extraction_types import (
    ExtractionDeadlineError,
    ExtractionLimitError,
    OcrLine,
    OcrUnavailableError,
    RawExtraction,
)

# Pillow decompression-bomb guard (defence in depth alongside explicit checks).
Image.MAX_IMAGE_PIXELS = C.MAX_PIXELS

_TESSERACT_VERSION_RE = re.compile(r"\bv?(\d+)\.(\d+)(?:\.(\d+))?(?:\.(\d+))?")
_MIN_TESSERACT_VERSION = (3, 5)
_TSV_REQUIRED_COLUMNS = (
    "block_num",
    "par_num",
    "line_num",
    "left",
    "top",
    "width",
    "height",
    "conf",
    "text",
)
_TSV_INT_COLUMNS = frozenset({
    "level",
    "page_num",
    "block_num",
    "par_num",
    "line_num",
    "word_num",
    "left",
    "top",
    "width",
    "height",
})


def _normalize_tessdata_dir(tessdata_dir: str | None) -> str | None:
    """Normalize an explicit tessdata directory without injecting quotes.

    Strips outer whitespace and one pair of matching surrounding double quotes
    (if a shell variable carried them), and strips trailing path separators on
    non-root paths so Windows ``CreateProcess`` argv serialization never treats
    a trailing backslash as escaping a closing quote.
    """
    if tessdata_dir is None:
        return None
    cleaned = tessdata_dir.strip()
    if len(cleaned) >= 2 and cleaned[0] == '"' and cleaned[-1] == '"':
        cleaned = cleaned[1:-1].strip()
    if not cleaned:
        return None
    if os.name == "nt":
        return os.path.normpath(cleaned)
    if re.match(r"^[A-Za-z]:[\\/]+$", cleaned):
        return cleaned[:2] + "\\"
    stripped = cleaned.rstrip("/\\")
    return stripped if stripped else cleaned


def _windows_hidden_startupinfo():
    """Suppress transient console windows when spawning Tesseract on Windows."""
    if hasattr(subprocess, "STARTUPINFO"):
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = subprocess.SW_HIDE
        return info
    return None


def _kill_process_bounded(proc: subprocess.Popen[bytes]) -> None:
    """Terminate/kill a Tesseract child process and close its pipes."""
    if proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=0.5)
        except (subprocess.TimeoutExpired, OSError):
            pass
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            proc.wait(timeout=2.0)
        except (subprocess.TimeoutExpired, OSError):
            pass
    for stream in (proc.stdout, proc.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass


@dataclass(frozen=True)
class OcrEngineConfig:
    tesseract_cmd: str = "tesseract"
    tessdata_dir: str | None = None
    lang: str = "eng"
    dpi: int = C.RASTER_DPI
    page_timeout: float = C.OCR_PAGE_TIMEOUT_SECONDS
    total_timeout: float = C.OCR_TOTAL_TIMEOUT_SECONDS
    text_cap: int = C.EXTRACTED_TEXT_CAP_BYTES
    max_pages: int = C.MAX_PDF_PAGES
    max_pixel_side: int = C.MAX_PIXEL_SIDE
    max_decoded_raster_bytes: int = C.MAX_DECODED_RASTER_BYTES

    def tesseract_args(self) -> list[str]:
        """Return explicit unquoted CLI option args (no shell, no shlex)."""
        # --psm 6: assume a uniform block of text (the fixed-template layout).
        args = ["--psm", "6"]
        tessdata = _normalize_tessdata_dir(self.tessdata_dir)
        if tessdata is not None:
            args.extend(["--tessdata-dir", tessdata])
        return args

    def tesseract_argv(self, input_path: str, output_base: str) -> list[str]:
        """Build the exact no-shell argv list for native Tesseract TSV OCR."""
        return [
            self.tesseract_cmd,
            input_path,
            output_base,
            "-l",
            self.lang,
            "-c",
            "tessedit_create_tsv=1",
            *self.tesseract_args(),
            "tsv",
        ]


def _check_tesseract(config: OcrEngineConfig) -> str:
    try:
        completed = subprocess.run(
            [config.tesseract_cmd, "--version"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=min(max(config.page_timeout, 1.0), 10.0),
            shell=False,
            startupinfo=_windows_hidden_startupinfo(),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise OcrUnavailableError(
            "Native Tesseract binary is unavailable or not executable."
        ) from error
    if completed.returncode != 0:
        raise OcrUnavailableError(
            f"Native Tesseract version check failed (exit {completed.returncode})."
        )
    output = completed.stdout.decode("utf-8", errors="replace")
    first_line = next((line.strip() for line in output.splitlines() if line.strip()), "")
    match = _TESSERACT_VERSION_RE.search(first_line)
    if match is None:
        raise OcrUnavailableError(
            "Native Tesseract returned an unrecognizable version banner."
        )
    major, minor = int(match.group(1)), int(match.group(2))
    if (major, minor) < _MIN_TESSERACT_VERSION:
        raise OcrUnavailableError(
            f"Native Tesseract version {major}.{minor} does not support TSV output."
        )
    return match.group(0).lstrip("vV")


def _parse_tsv_data(tsv_text: str) -> dict[str, list]:
    """Parse Tesseract TSV output into column lists across LF and CRLF inputs."""
    raw_lines = [line for line in tsv_text.splitlines() if line]
    if not raw_lines:
        return {col: [] for col in _TSV_REQUIRED_COLUMNS}
    header = raw_lines[0].split("\t")
    if not set(_TSV_REQUIRED_COLUMNS).issubset(header):
        raise OcrUnavailableError("Native Tesseract produced malformed TSV output.")
    result: dict[str, list] = {head: [] for head in header}
    if len(raw_lines) < 2:
        return result
    col_count = len(header)
    for line in raw_lines[1:]:
        cells = line.split("\t", maxsplit=col_count - 1)
        if len(cells) < col_count:
            cells.extend([""] * (col_count - len(cells)))
        for idx, head in enumerate(header):
            raw_val = cells[idx]
            if head in _TSV_INT_COLUMNS:
                try:
                    val: int | float | str = int(float(raw_val))
                except ValueError:
                    val = 0
            elif head == "conf":
                try:
                    val = float(raw_val)
                except ValueError:
                    val = -1.0
            else:
                val = raw_val
            result[head].append(val)
    return result


def _run_tesseract_tsv(
    img: "Image.Image", config: OcrEngineConfig, timeout: float
) -> dict[str, list]:
    """Run native Tesseract directly via explicit argv (no shell / no shlex).

    Passing ``--tessdata-dir`` as an unquoted argv pair avoids Windows
    ``shlex.split(..., posix=False)`` quote-preservation bugs on paths with
    spaces (e.g. ``C:\\Program Files\\Tesseract-OCR\\tessdata``), and explicitly
    distinguishes subprocess timeouts (:class:`ExtractionDeadlineError`) from
    native binary/initialization/language-data errors (:class:`OcrUnavailableError`).
    """
    with tempfile.TemporaryDirectory(prefix="cai_ocr_") as tmpdir:
        input_path = os.path.join(tmpdir, "input.png")
        output_base = os.path.join(tmpdir, "output")
        img.save(input_path, format="PNG")
        argv = config.tesseract_argv(input_path, output_base)
        child_env = dict(os.environ)
        tessdata = _normalize_tessdata_dir(config.tessdata_dir)
        if tessdata is not None:
            child_env["TESSDATA_PREFIX"] = tessdata
        elif "TESSDATA_PREFIX" in child_env:
            env_tessdata = _normalize_tessdata_dir(child_env["TESSDATA_PREFIX"])
            if env_tessdata is None:
                child_env.pop("TESSDATA_PREFIX", None)
            else:
                child_env["TESSDATA_PREFIX"] = env_tessdata
        try:
            proc = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=child_env,
                shell=False,
                startupinfo=_windows_hidden_startupinfo(),
            )
        except OSError as error:
            raise OcrUnavailableError(
                "Native Tesseract binary is unavailable or not executable."
            ) from error
        try:
            _stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            _kill_process_bounded(proc)
            raise ExtractionDeadlineError("OCR page deadline exceeded.") from error
        except BaseException:
            _kill_process_bounded(proc)
            raise
        if proc.returncode != 0:
            detail = " ".join(stderr.decode("utf-8", errors="replace").split())[:240]
            raise OcrUnavailableError(
                f"Native Tesseract execution failed (exit {proc.returncode}): "
                f"{detail or 'no stderr output'}"
            )
        tsv_path = Path(f"{output_base}.tsv")
        if not tsv_path.is_file():
            raise OcrUnavailableError("Native Tesseract did not produce TSV output.")
        tsv_text = tsv_path.read_text(encoding="utf-8", errors="replace")
    return _parse_tsv_data(tsv_text)


def _guard_pixels(width: int, height: int, config: OcrEngineConfig) -> None:
    if width > config.max_pixel_side or height > config.max_pixel_side:
        raise ExtractionLimitError("Image exceeds the maximum pixel side.")
    if width * height > C.MAX_PIXELS:
        raise ExtractionLimitError("Image exceeds the maximum pixel count.")
    # RGB decoded raster memory bound.
    if width * height * 3 > config.max_decoded_raster_bytes:
        raise ExtractionLimitError("Decoded raster exceeds the memory bound.")


def _reject_text_overflow(text: str, cap: int) -> str:
    """Return the text unchanged, or REJECT it if over the aggregate cap.

    T2-R4: over-cap extracted text is a hard rejection, never a silent
    truncation that would misrepresent the document or its digest.
    """
    if len(text.encode("utf-8")) > cap:
        raise ExtractionLimitError("Extracted text exceeds the aggregate cap.")
    return text


def _ocr_image(img: "Image.Image", page_number: int, config: OcrEngineConfig,
               deadline: float) -> tuple[str, list[OcrLine]]:
    if time.monotonic() >= deadline:
        raise ExtractionDeadlineError("OCR total deadline exceeded.")
    _guard_pixels(img.width, img.height, config)
    if img.mode != "RGB":
        img = img.convert("RGB")
    remaining = max(0.1, deadline - time.monotonic())
    timeout = min(config.page_timeout, remaining)
    data = _run_tesseract_tsv(img, config, timeout)
    lines = _group_lines(data, page_number)
    text = "\n".join(line.text for line in lines)
    return text, lines


def _group_lines(data: dict, page_number: int) -> list[OcrLine]:
    """Group Tesseract word boxes into lines with mean confidence in [0, 1]."""
    buckets: dict[tuple[int, int, int], list[int]] = {}
    n = len(data["text"])
    for i in range(n):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        buckets.setdefault(key, []).append(i)
    lines: list[OcrLine] = []
    for key in sorted(buckets):
        idxs = buckets[key]
        words = [data["text"][i].strip() for i in idxs]
        confs = [float(data["conf"][i]) for i in idxs if float(data["conf"][i]) >= 0]
        confidence = (sum(confs) / len(confs) / 100.0) if confs else None
        left = min(data["left"][i] for i in idxs)
        top = min(data["top"][i] for i in idxs)
        right = max(data["left"][i] + data["width"][i] for i in idxs)
        bottom = max(data["top"][i] + data["height"][i] for i in idxs)
        lines.append(
            OcrLine(
                page_number=page_number,
                text=" ".join(words),
                confidence=confidence,
                bbox=(left, top, right, bottom),
            )
        )
    return lines


def _pdf_page_text(data: bytes, page_index: int) -> str:
    try:
        text = _pdfminer_extract_text(
            io.BytesIO(data), page_numbers=[page_index], maxpages=1,
        )
    except Exception:  # noqa: BLE001 - malformed PDF text layer -> fall back to raster
        return ""
    return text or ""


def _looks_like_text_layer(text: str) -> bool:
    stripped = "".join(ch for ch in text if ch.isalpha())
    return len(stripped) >= 24


def _extract_pdf(data: bytes, config: OcrEngineConfig, deadline: float) -> RawExtraction:
    pdf = pdfium.PdfDocument(io.BytesIO(data))
    try:
        page_count = len(pdf)
        if page_count < 1:
            raise ExtractionLimitError("PDF has no pages.")
        if page_count > config.max_pages:
            raise ExtractionLimitError("PDF exceeds the maximum page count.")

        # Per-page text extraction preserves real page provenance (T2-R4).
        page_texts: list[str] = []
        for index in range(page_count):
            if time.monotonic() >= deadline:
                raise ExtractionDeadlineError("OCR total deadline exceeded.")
            page_texts.append(_pdf_page_text(data, index))
        aggregate = "\n".join(page_texts)

        if _looks_like_text_layer(aggregate):
            lines: list[OcrLine] = []
            for index, text in enumerate(page_texts):
                for ln in text.splitlines():
                    if ln.strip():
                        lines.append(OcrLine(page_number=index + 1, text=ln, confidence=None))
            full_text = _reject_text_overflow(aggregate, config.text_cap)
            return RawExtraction(
                mode=C.MODE_PDF_TEXT, engine_name="pdfminer",
                engine_version=pdfminer.__version__, page_count=page_count,
                pixel_width=None, pixel_height=None, full_text=full_text, lines=tuple(lines),
            )

        # Scanned PDF: rasterize each page and run genuine Tesseract OCR.
        version = _check_tesseract(config)
        all_lines: list[OcrLine] = []
        pieces: list[str] = []
        width = height = None
        scale = config.dpi / 72.0
        for index in range(page_count):
            if time.monotonic() >= deadline:
                raise ExtractionDeadlineError("OCR total deadline exceeded.")
            page = pdf[index]
            # T2-R4: guard the rendered pixel size BEFORE rendering/decoding.
            point_width, point_height = page.get_size()
            render_w = int(math.ceil(point_width * scale))
            render_h = int(math.ceil(point_height * scale))
            _guard_pixels(render_w, render_h, config)
            bitmap = page.render(scale=scale)
            img = bitmap.to_pil()
            _guard_pixels(img.width, img.height, config)  # actual size, defence in depth
            width, height = img.size
            page_text, lines = _ocr_image(img, index + 1, config, deadline)
            pieces.append(page_text)
            all_lines.extend(lines)
            _reject_text_overflow("\n".join(pieces), config.text_cap)
        full_text = _reject_text_overflow("\n".join(pieces), config.text_cap)
        return RawExtraction(
            mode=C.MODE_RASTER_OCR, engine_name="tesseract", engine_version=version,
            page_count=page_count, pixel_width=width, pixel_height=height,
            full_text=full_text, lines=tuple(all_lines),
        )
    finally:
        pdf.close()


def _extract_image(data: bytes, media_type: str, config: OcrEngineConfig,
                   deadline: float) -> RawExtraction:
    version = _check_tesseract(config)
    try:
        img = Image.open(io.BytesIO(data))
        # T2-R4: Image.open parses the header only; guard the declared pixel
        # dimensions BEFORE load() allocates the decoded raster.
        _guard_pixels(img.width, img.height, config)
        img.load()
    except ExtractionLimitError:
        raise
    except Exception as error:  # noqa: BLE001
        raise ExtractionLimitError("Malformed or unsupported raster image.") from error
    _guard_pixels(img.width, img.height, config)
    text, lines = _ocr_image(img, 1, config, deadline)
    text = _reject_text_overflow(text, config.text_cap)
    return RawExtraction(
        mode=C.MODE_RASTER_OCR, engine_name="tesseract", engine_version=version,
        page_count=1, pixel_width=img.width, pixel_height=img.height,
        full_text=text, lines=tuple(lines),
    )


def extract(data: bytes, media_type: str, config: OcrEngineConfig | None = None) -> RawExtraction:
    """Extract raw text + lines from an admitted document, genuinely and bounded."""
    config = config or OcrEngineConfig()
    deadline = time.monotonic() + config.total_timeout
    if media_type == C.MEDIA_PDF:
        return _extract_pdf(data, config, deadline)
    if media_type in (C.MEDIA_PNG, C.MEDIA_JPEG):
        return _extract_image(data, media_type, config, deadline)
    raise ExtractionLimitError("Unsupported media type for extraction.")
