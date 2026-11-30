"""T2-R4 regressions: worker contract + resource boundaries.

Covers strict response schema / identity-echo validation, bounded concurrency,
a real processing deadline, pre-decode pixel guards, text-overflow rejection
(no silent truncation) and correct per-page provenance for text-layer PDFs.
Genuine PDF extraction + native Tesseract are preserved (see EVIDENCE.md).
"""

from __future__ import annotations

import json
import os
import struct
import sys
import threading
import time
import uuid
import zlib
from pathlib import Path

import pytest

from backend.app.term1_c2_documents import constants as C
from backend.app.term1_c2_documents.extraction_types import (
    ExtractionDeadlineError,
    ExtractionLimitError,
    OcrUnavailableError,
)
from backend.app.term1_c2_documents.fixture_manifest import load_manifest
from backend.app.term1_c2_documents.ocr_engine import (
    OcrEngineConfig,
    _ocr_image,
    _parse_tsv_data,
    extract,
)
from backend.app.term1_c2_documents.storage import PrivateDocStore
from backend.app.term1_c2_documents.worker import build_server
from backend.app.term1_c2_documents.worker_client import HttpOcrWorkerClient, WorkerUnavailableError

from ._win_acl import provision_private_doc_root
from .conftest import ocr_engine_config, requires_native_ocr

FIXTURES = Path(__file__).resolve().parents[3] / "backend" / "app" / "term1_c2_documents" / "fixtures"
TOKEN = "c2-test-ocr-ipc-token-0000000000000001"


# --- pre-decode pixel guard --------------------------------------------------
def _png_header(width: int, height: int) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = b"IHDR" + ihdr_data
    return sig + struct.pack(">I", len(ihdr_data)) + chunk + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)


# _extract_image checks native Tesseract availability before Pillow header decode;
# Tesseract-free structural pixel rejection is covered in test_c2_resource_limits.py.
@requires_native_ocr
def test_oversized_image_rejected_before_decode():
    # A 5000x5000 PNG header (no pixel data) must be rejected from the header
    # dimensions alone, before Image.load() allocates a decoded raster.
    data = _png_header(5000, 5000)
    with pytest.raises(ExtractionLimitError):
        extract(data, C.MEDIA_PNG, ocr_engine_config())


# --- text overflow rejection (no truncation) --------------------------------
def test_extracted_text_overflow_is_rejected_not_truncated():
    data = (FIXTURES / "resting_text.pdf").read_bytes()
    config = OcrEngineConfig(tesseract_cmd=ocr_engine_config().tesseract_cmd,
                             tessdata_dir=ocr_engine_config().tessdata_dir, text_cap=16)
    with pytest.raises(ExtractionLimitError):
        extract(data, C.MEDIA_PDF, config)


# --- real processing deadline -----------------------------------------------
def test_total_deadline_exceeded_raises():
    data = (FIXTURES / "resting_text.pdf").read_bytes()
    config = OcrEngineConfig(tesseract_cmd=ocr_engine_config().tesseract_cmd,
                             tessdata_dir=ocr_engine_config().tessdata_dir, total_timeout=0.0)
    with pytest.raises(ExtractionDeadlineError):
        extract(data, C.MEDIA_PDF, config)


# --- per-page provenance for text PDFs --------------------------------------
def _content_obj(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    return b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"


def _two_page_pdf() -> bytes:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 5 0 R "
        b"/Resources << /Font << /F1 6 0 R >> >> >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 7 0 R "
        b"/Resources << /Font << /F1 6 0 R >> >> >>",
        _content_obj("PageOneAlphaText"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        _content_obj("PageTwoBetaText"),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n").encode()
    return bytes(out)


def test_text_pdf_lines_carry_real_page_provenance():
    raw = extract(_two_page_pdf(), C.MEDIA_PDF, ocr_engine_config())
    assert raw.mode == C.MODE_PDF_TEXT
    assert raw.page_count == 2
    pages = {line.page_number for line in raw.lines}
    assert pages == {1, 2}  # not a constant page 1
    assert any(line.page_number == 2 and "PageTwoBetaText" in line.text for line in raw.lines)


# --- strict response schema / identity echo ---------------------------------
def _valid_extract_response(document_id, sha, template):
    import hashlib
    text = "Age: 54"
    return {
        "ok": True, "document_id": document_id, "content_sha256": sha,
        "fixture_template_id": template, "mode": C.MODE_PDF_TEXT,
        "engine_name": "pdfminer", "engine_version": "20250506", "page_count": 1,
        "pixel_width": None, "pixel_height": None, "full_text": text,
        "raw_text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "extracted_text_bytes": len(text.encode()),
        "lines": [{"page_number": 1, "text": text, "confidence": None, "bbox": None}],
    }


def _fake_worker(response_factory):
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            request = json.loads(self.rfile.read(length).decode())
            payload = response_factory(request)
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


@pytest.mark.parametrize("mutate", [
    lambda r, req: r.update(document_id=str(uuid.uuid4())),       # wrong document echo
    lambda r, req: r.update(content_sha256="f" * 64),             # wrong digest echo
    lambda r, req: r.update(raw_text_sha256="f" * 64),            # wrong text digest
    lambda r, req: r.update(extracted_text_bytes=999),            # wrong byte count
    lambda r, req: r.update(extra_key="x"),                       # unknown key
    lambda r, req: r.update(mode="BOGUS"),                        # invalid mode
    lambda r, req: r["lines"][0].update(confidence=5.0),          # non-finite/out-of-range
])
def test_client_rejects_mismatched_or_malformed_response(mutate):
    document_id = str(uuid.uuid4())
    sha = "a" * 64

    def factory(request):
        response = _valid_extract_response(document_id, sha, C.TEMPLATE_RESTING)
        mutate(response, request)
        return response

    server, thread = _fake_worker(factory)
    port = server.server_address[1]
    try:
        client = HttpOcrWorkerClient(f"http://127.0.0.1:{port}", TOKEN)
        with pytest.raises(WorkerUnavailableError):
            client.extract(document_id=document_id,
                           storage_key=f"{uuid.uuid4()}/{uuid.uuid4()}.bin",
                           content_sha256=sha, byte_size=100, media_type=C.MEDIA_PDF,
                           fixture_template_id=C.TEMPLATE_RESTING, fixture_file_sha256=sha)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


# --- bounded concurrency ----------------------------------------------------
def test_worker_bounds_simultaneous_parser_jobs(tmp_path, monkeypatch):
    import backend.app.term1_c2_documents.worker as wmod

    started = threading.Event()
    release = threading.Event()

    def slow_extract(self, **kwargs):
        started.set()
        release.wait(timeout=10)
        return {"ok": False, "code": "worker_unavailable", "reason": "done"}

    monkeypatch.setattr(wmod.WorkerCore, "extract", slow_extract)
    store = PrivateDocStore(provision_private_doc_root(tmp_path / "docs", allowed_base=tmp_path))
    server = build_server(port=0, store=store, engine_config=ocr_engine_config(),
                          token=TOKEN, manifest=load_manifest(), max_concurrency=1)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    sha = next(iter(load_manifest().entries))
    entry = load_manifest().lookup(sha)
    request = {
        "document_id": str(uuid.uuid4()), "storage_key": f"{uuid.uuid4()}/{uuid.uuid4()}.bin",
        "content_sha256": sha, "byte_size": entry.byte_size,
        "declared_media_type": entry.media_type, "fixture_template_id": entry.template_id,
        "fixture_file_sha256": sha,
    }
    import urllib.request
    import urllib.error

    def post():
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{C.IPC_EXTRACT_PATH}",
            data=json.dumps(request).encode(), method="POST",
            headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read().decode())

    results = []
    first = threading.Thread(target=lambda: results.append(("first", post())))
    first.start()
    assert started.wait(timeout=10)  # first job holds the only slot
    second_status, second_body = post()  # second must be refused immediately
    release.set()
    first.join(timeout=10)
    try:
        assert second_status == 503
        assert second_body["code"] == "worker_unavailable"
        assert second_body["reason"] == "busy"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


# --- W2: Windows path-with-spaces argv handling & error classification ------
def test_tesseract_argv_handles_windows_and_posix_paths_with_spaces_without_literal_quotes(tmp_path):
    win_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    win_tessdata = r"C:\Program Files\Tesseract-OCR\tessdata"
    for raw_dir in (
        win_tessdata,
        f'"{win_tessdata}"',
        win_tessdata + "\\",
        f'  "{win_tessdata}\\"  ',
    ):
        cfg = OcrEngineConfig(tesseract_cmd=win_cmd, tessdata_dir=raw_dir)
        argv = cfg.tesseract_argv(r"C:\Temp\in file.png", r"C:\Temp\out base")
        assert argv[0] == win_cmd
        idx = argv.index("--tessdata-dir")
        assert argv[idx + 1] == win_tessdata
        # No argv element may carry literal quotes (which Windows shlex.split
        # with posix=False previously leaked into Tesseract CLI args).
        assert all('"' not in arg for arg in argv)

    native_dir = tmp_path / "ocr tools" / "tess data"
    native_cfg = OcrEngineConfig(
        tesseract_cmd=str(tmp_path / "ocr tools" / "tesseract"),
        tessdata_dir=f'"{native_dir}{os.sep}"',
    )
    native_argv = native_cfg.tesseract_argv(
        str(tmp_path / "a b" / "in.png"), str(tmp_path / "a b" / "out")
    )
    idx = native_argv.index("--tessdata-dir")
    assert native_argv[idx + 1] == str(native_dir)
    assert all('"' not in arg for arg in native_argv)

    default_cfg = OcrEngineConfig(tesseract_cmd="tesseract", tessdata_dir=None)
    assert "--tessdata-dir" not in default_cfg.tesseract_argv("in.png", "out")


def test_ocr_engine_distinguishes_native_init_failure_from_timeout(monkeypatch):
    """Subprocess error-classification regression (not an OCR extraction substitute).

    Verifies that native Tesseract initialization / language-data failures raise
    OcrUnavailableError (never ExtractionDeadlineError), while actual subprocess
    timeouts terminate the child process and raise ExtractionDeadlineError.
    """
    from PIL import Image
    import backend.app.term1_c2_documents.ocr_engine as omod

    blank = Image.new("RGB", (64, 32), "white")

    # 1. Missing binary -> OcrUnavailableError (not ExtractionDeadlineError).
    missing_cfg = OcrEngineConfig(
        tesseract_cmd=str(Path("/nonexistent-path-with spaces/tesseract-missing-bin")),
        tessdata_dir=r"C:\Program Files\Tesseract-OCR\tessdata",
    )
    with pytest.raises(OcrUnavailableError) as exc_missing:
        _ocr_image(blank, 1, missing_cfg, time.monotonic() + 5.0)
    assert not isinstance(exc_missing.value, ExtractionDeadlineError)

    # 2. Real OS subprocess exiting non-zero (simulating Tesseract language-data
    #    initialization failure) -> OcrUnavailableError, never timeout.
    fail_cfg = OcrEngineConfig(
        tesseract_cmd=sys.executable,
        tessdata_dir=r"C:\Program Files\Tesseract-OCR\tessdata",
    )
    monkeypatch.setattr(
        OcrEngineConfig,
        "tesseract_argv",
        lambda self, _inp, _out: [
            sys.executable,
            "-c",
            "import sys; sys.stderr.write('Error opening data file eng.traineddata\\n'); sys.exit(1)",
        ],
    )
    with pytest.raises(OcrUnavailableError, match="eng.traineddata") as exc_init:
        _ocr_image(blank, 1, fail_cfg, time.monotonic() + 5.0)
    assert not isinstance(exc_init.value, ExtractionDeadlineError)

    # 3. Real OS subprocess stalling past page_timeout -> ExtractionDeadlineError
    #    and bounded child termination.
    stall_cfg = OcrEngineConfig(tesseract_cmd=sys.executable, page_timeout=0.2, total_timeout=5.0)
    monkeypatch.setattr(
        OcrEngineConfig,
        "tesseract_argv",
        lambda self, _inp, _out: [sys.executable, "-c", "import time; time.sleep(30)"],
    )
    started = time.monotonic()
    with pytest.raises(ExtractionDeadlineError):
        _ocr_image(blank, 1, stall_cfg, time.monotonic() + 5.0)
    assert time.monotonic() - started < 8.0

    # 4. Verify real Popen call uses shell=False, unquoted path-with-spaces argv,
    #    and clean child TESSDATA_PREFIX without mutating parent os.environ.
    monkeypatch.undo()
    captured: dict = {}
    env_before = os.environ.get("TESSDATA_PREFIX")

    class _FakeFailingProc:
        returncode = 1
        stdout = None
        stderr = None

        def poll(self):
            return 1

        def communicate(self, timeout=None):
            return b"", b"simulated init failure"

    def record_popen(argv, **kwargs):
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return _FakeFailingProc()

    monkeypatch.setattr(omod.subprocess, "Popen", record_popen)
    space_cfg = OcrEngineConfig(
        tesseract_cmd=r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        tessdata_dir=r'"C:\Program Files\Tesseract-OCR\tessdata\"',
    )
    with pytest.raises(OcrUnavailableError):
        _ocr_image(blank, 1, space_cfg, time.monotonic() + 5.0)
    assert captured["kwargs"]["shell"] is False
    idx = captured["argv"].index("--tessdata-dir")
    assert captured["argv"][idx + 1] == r"C:\Program Files\Tesseract-OCR\tessdata"
    assert captured["kwargs"]["env"]["TESSDATA_PREFIX"] == r"C:\Program Files\Tesseract-OCR\tessdata"
    assert os.environ.get("TESSDATA_PREFIX") == env_before


def test_parse_tsv_data_handles_crlf_and_empty_tables():
    crlf_tsv = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\r\n"
        "1\t1\t0\t0\t0\t0\t0\t0\t100\t100\t-1\t\r\n"
        "5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t96.45\tAge:\r\n"
        "5\t1\t1\t1\t1\t2\t45\t20\t20\t12\t94.00\t54\r\n"
    )
    parsed = _parse_tsv_data(crlf_tsv, image_size=(100, 100))
    assert parsed["text"] == ["", "Age:", "54"]
    assert parsed["conf"] == [-1.0, 96.45, 94.0]
    assert parsed["left"] == [0, 10, 45]

    # Valid LF TSV with omitted trailing empty text cell on structural row and tab inside text.
    lf_tsv = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        "1\t1\t0\t0\t0\t0\t0\t0\t100\t100\t-1\n"
        "5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t95.0\tA\tB\n"
    )
    parsed_lf = _parse_tsv_data(lf_tsv, image_size=(100, 100))
    assert parsed_lf["text"] == ["", "A\tB"]

    # Valid header-only TSV (blank image / zero OCR tokens) stays valid and empty.
    header_only = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\r\n"
    )
    empty = _parse_tsv_data(header_only, image_size=(100, 100))
    assert empty["text"] == []

    # Valid structural-only no-text TSV stays valid and groups to zero lines.
    from backend.app.term1_c2_documents.ocr_engine import _group_lines

    no_text_tsv = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        "1\t1\t0\t0\t0\t0\t0\t0\t100\t100\t-1\t\n"
        "2\t1\t1\t0\t0\t0\t0\t0\t100\t100\t-1\t\n"
    )
    assert _group_lines(_parse_tsv_data(no_text_tsv, image_size=(100, 100)), 1) == []


def test_parse_tsv_data_rejects_corrupt_malformed_and_out_of_bounds_output():
    hdr = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    bad_cases = [
        # Empty / whitespace-only output.
        "",
        "   \r\n\t\n",
        # Missing required columns.
        "bad_col\tother\r\n1\t2\r\n",
        # Empty column header.
        hdr + "\t\n",
        # Duplicate column header.
        hdr + "\ttext\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t95.0\tAge:\tEXTRA\n",
        # text column not final.
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\ttext\tconf\n"
        "5\t1\t1\t1\t1\t1\t10\t20\t30\t12\tAge:\t95.0\n",
        # Blank interior line.
        f"{hdr}\n\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t95.0\tAge:\n",
        # Truncated row (missing required numeric/conf columns).
        f"{hdr}\n5\t1\t1\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\n",
        # Malformed integer fields (alpha, float, empty, negative).
        f"{hdr}\n5\t1\t1\t1\t1\t1\tBAD\t20\t30\t12\t95.0\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10.5\t20\t30\t12\t95.0\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t\t20\t30\t12\t95.0\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t-5\t20\t30\t12\t95.0\tAge:\n",
        # Out-of-range level.
        f"{hdr}\n0\t1\t1\t1\t1\t1\t10\t20\t30\t12\t95.0\tAge:\n",
        f"{hdr}\n6\t1\t1\t1\t1\t1\t10\t20\t30\t12\t95.0\tAge:\n",
        # Degenerate zero-dimension word geometry.
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t0\t12\t95.0\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t0\t95.0\tAge:\n",
        # Out-of-bounds geometry for (100, 100) image.
        f"{hdr}\n5\t1\t1\t1\t1\t1\t90\t20\t30\t12\t95.0\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t95\t30\t12\t95.0\tAge:\n",
        # Non-finite, out-of-range, non-numeric, or -1 conf on word text.
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\tnan\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\tinf\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t-inf\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t999.0\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t-0.5\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t-2\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\tBAD\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t9_5\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t1e2\tAge:\n",
        f"{hdr}\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t-1\tAge:\n",
        # Non-word structural row carrying text.
        f"{hdr}\n4\t1\t1\t1\t1\t0\t10\t20\t30\t12\t95.0\tAge:\n",
    ]
    for sample in bad_cases:
        with pytest.raises(OcrUnavailableError) as exc:
            _parse_tsv_data(sample, image_size=(100, 100))
        assert not isinstance(exc.value, ExtractionDeadlineError)


def test_tesseract_runner_rejects_empty_non_utf8_and_corrupt_tsv_as_unavailable(monkeypatch):
    """Zero-exit subprocess producing missing, empty, non-UTF-8, or corrupt TSV must raise OcrUnavailableError."""
    import time
    from PIL import Image
    from backend.app.term1_c2_documents.ocr_engine import OcrEngineConfig, _ocr_image

    blank = Image.new("RGB", (100, 100), "white")
    cfg = OcrEngineConfig(tesseract_cmd=sys.executable, page_timeout=5.0, total_timeout=10.0)

    for script in (
        # Exit 0 without writing output.tsv at all.
        "pass",
        # Empty output.tsv (0 bytes) on exit 0.
        "import sys, pathlib; pathlib.Path(sys.argv[1]).write_bytes(b'')",
        # Invalid UTF-8 bytes in output.tsv on exit 0.
        "import sys, pathlib; pathlib.Path(sys.argv[1]).write_bytes(b'level\\ttext\\n\\xff\\xfe\\n')",
        # Truncated/corrupt TSV in output.tsv on exit 0.
        (
            "import sys, pathlib; pathlib.Path(sys.argv[1]).write_text("
            "'level\\tpage_num\\tblock_num\\tpar_num\\tline_num\\tword_num\\tleft\\ttop\\twidth\\theight\\tconf\\ttext\\n"
            "5\\t1\\t1\\n', encoding='utf-8')"
        ),
    ):
        monkeypatch.setattr(
            OcrEngineConfig,
            "tesseract_argv",
            lambda self, _inp, _out, _s=script: [sys.executable, "-c", _s, f"{_out}.tsv"],
        )
        with pytest.raises(OcrUnavailableError) as exc:
            _ocr_image(blank, 1, cfg, time.monotonic() + 5.0)
        assert not isinstance(exc.value, ExtractionDeadlineError)

    # Genuine valid header-only output.tsv on exit 0 succeeds with empty page text.
    valid_empty = (
        "import sys, pathlib; pathlib.Path(sys.argv[1]).write_bytes("
        "b'level\\tpage_num\\tblock_num\\tpar_num\\tline_num\\tword_num\\tleft\\ttop\\twidth\\theight\\tconf\\ttext\\r\\n')"
    )
    monkeypatch.setattr(
        OcrEngineConfig,
        "tesseract_argv",
        lambda self, _inp, _out: [sys.executable, "-c", valid_empty, f"{_out}.tsv"],
    )
    text, lines = _ocr_image(blank, 1, cfg, time.monotonic() + 5.0)
    assert text == ""
    assert lines == []

    # Genuine valid CRLF word output.tsv produces exact text, bbox, and confidence.
    valid_words = (
        "import sys, pathlib; pathlib.Path(sys.argv[1]).write_bytes("
        "b'level\\tpage_num\\tblock_num\\tpar_num\\tline_num\\tword_num\\tleft\\ttop\\twidth\\theight\\tconf\\ttext\\r\\n"
        "5\\t1\\t1\\t1\\t1\\t1\\t10\\t20\\t30\\t12\\t96.0\\tAge:\\r\\n"
        "5\\t1\\t1\\t1\\t1\\t2\\t45\\t20\\t20\\t12\\t94.0\\t54\\r\\n')"
    )
    monkeypatch.setattr(
        OcrEngineConfig,
        "tesseract_argv",
        lambda self, _inp, _out: [sys.executable, "-c", valid_words, f"{_out}.tsv"],
    )
    text, lines = _ocr_image(blank, 1, cfg, time.monotonic() + 5.0)
    assert text == "Age: 54"
    assert len(lines) == 1
    assert lines[0].bbox == (10, 20, 65, 32)
    assert lines[0].confidence == pytest.approx(0.95)


@requires_native_ocr
def test_native_tesseract_missing_tessdata_dir_with_spaces_raises_unavailable_not_deadline(tmp_path):
    """Genuine native Tesseract run against a nonexistent space-containing tessdata dir.

    Executes only when native Tesseract is installed; proves real native
    language-data initialization failure raises OcrUnavailableError, never
    ExtractionDeadlineError.
    """
    missing_tessdata = tmp_path / "missing tess data"
    missing_tessdata.mkdir()
    cfg = OcrEngineConfig(
        tesseract_cmd=ocr_engine_config().tesseract_cmd,
        tessdata_dir=str(missing_tessdata),
    )
    data = (FIXTURES / "resting.png").read_bytes()
    with pytest.raises(OcrUnavailableError) as exc:
        extract(data, C.MEDIA_PNG, cfg)
    assert not isinstance(exc.value, ExtractionDeadlineError)
