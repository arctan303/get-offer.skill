"""Cross-platform DOCX to PDF exporter with page-count and 1-page overflow check.

Tries native Microsoft Word / WPS COM on Windows for exact fidelity, and falls back
to LibreOffice (`soffice --headless`) across Windows, macOS, and Linux. Optionally
renders page PNG previews into `.work/` when `pymupdf` (`fitz`) is installed.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def count_pdf_pages(pdf_path: Path) -> int:
    try:
        import fitz  # type: ignore

        with fitz.open(pdf_path) as doc:
            return len(doc)
    except Exception:
        pass

    data = pdf_path.read_bytes()
    # Match PDF page objects (/Type /Page, not /Type /Pages)
    pages = re.findall(rb"/Type\s*/Page\b(?!s)", data)
    if pages:
        return len(pages)
    counts = [int(m.group(1)) for m in re.finditer(rb"/Count\s+(\d+)", data)]
    return max(counts) if counts else 0


def render_pdf_pngs(pdf_path: Path, out_dir: Path, dpi: int = 150) -> list[str]:
    rendered: list[str] = []
    try:
        import fitz  # type: ignore

        out_dir.mkdir(parents=True, exist_ok=True)
        with fitz.open(pdf_path) as doc:
            for idx, page in enumerate(doc, start=1):
                pix = page.get_pixmap(dpi=dpi)
                png_path = out_dir / f"{pdf_path.stem}_page_{idx}.png"
                pix.save(png_path)
                rendered.append(str(png_path))
    except Exception:
        pass
    return rendered


def export_with_windows_com(docx_path: Path, pdf_path: Path) -> tuple[bool, str, int, str]:
    ps_script = Path(__file__).resolve().parent / "export_docx_pdf.ps1"
    if sys.platform != "win32" or not ps_script.exists():
        return False, "none", 0, "Not on Windows"
    proc = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ps_script),
            "-Docx",
            str(docx_path),
            "-Pdf",
            str(pdf_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    if proc.returncode == 0 and pdf_path.exists():
        engine = "word_com"
        pages = 0
        m = re.search(r"ENGINE=(\w+);PAGES=(\d+)", proc.stdout)
        if m:
            engine = f"{m.group(1)}_com"
            pages = int(m.group(2))
        return True, engine, pages, ""
    return False, "none", 0, (proc.stderr or proc.stdout).strip()


def find_libreoffice() -> str | None:
    for cmd in ("soffice", "libreoffice"):
        found = shutil.which(cmd)
        if found:
            return found
    if sys.platform == "win32":
        candidates = [
            Path("C:/Program Files/LibreOffice/program/soffice.exe"),
            Path("C:/Program Files (x86)/LibreOffice/program/soffice.exe"),
        ]
        for c in candidates:
            if c.exists():
                return str(c)
    elif sys.platform == "darwin":
        mac_app = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
        if mac_app.exists():
            return str(mac_app)
    return None


def export_with_libreoffice(docx_path: Path, pdf_path: Path) -> tuple[bool, str, str]:
    soffice = find_libreoffice()
    if not soffice:
        return False, "none", "LibreOffice (soffice) not found on PATH."
    tmp_dir = pdf_path.parent / ".soffice_export_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(tmp_dir), str(docx_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            check=False,
        )
        generated = tmp_dir / f"{docx_path.stem}.pdf"
        if proc.returncode == 0 and generated.exists():
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(generated), str(pdf_path))
            return True, "libreoffice", ""
        return False, "none", (proc.stderr or proc.stdout).strip()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def export_docx_to_pdf(
    docx_path: Path,
    pdf_path: Path,
    *,
    max_pages: int = 1,
    render_dir: Path | None = None,
) -> dict:
    docx_path = docx_path.resolve()
    pdf_path = pdf_path.resolve()
    if not docx_path.exists():
        raise FileNotFoundError(f"DOCX input does not exist: {docx_path}")

    ok, engine, reported_pages, err_com = export_with_windows_com(docx_path, pdf_path)
    err_lo = ""
    if not ok:
        ok, engine, err_lo = export_with_libreoffice(docx_path, pdf_path)

    if not ok:
        return {
            "exported": False,
            "docx": str(docx_path),
            "pdf": str(pdf_path),
            "engine": "unavailable",
            "error": (
                "No local DOCX-to-PDF converter succeeded (tried Word/WPS COM and LibreOffice). "
                f"COM detail: {err_com or 'N/A'} | LibreOffice detail: {err_lo or 'N/A'}"
            ),
            "remedy": "Open the generated .docx in Word/WPS/LibreOffice to export PDF, or install LibreOffice.",
        }

    pages = reported_pages or count_pdf_pages(pdf_path)
    rendered = render_pdf_pngs(pdf_path, render_dir) if render_dir else []
    overflow = pages > max_pages if pages > 0 else False

    advice = ""
    if overflow:
        advice = (
            f"Resume spans {pages} pages (target <= {max_pages}). "
            "Trim low-relevance bullets or slightly tighten role spacing in theme JSON before finalizing."
        )

    return {
        "exported": True,
        "docx": str(docx_path),
        "pdf": str(pdf_path),
        "engine": engine,
        "pages": pages,
        "max_pages_target": max_pages,
        "one_page_overflow": overflow,
        "layout_advice": advice,
        "rendered_pngs": rendered,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Export resume DOCX to PDF and verify page count.")
    parser.add_argument("--docx", type=Path, required=True, help="Input .docx path.")
    parser.add_argument("--pdf", type=Path, required=True, help="Output .pdf path.")
    parser.add_argument("--max-pages", type=int, default=1, help="Expected maximum page count (default: 1).")
    parser.add_argument("--render-dir", type=Path, default=None, help="Optional folder to rasterize page PNGs.")
    args = parser.parse_args()

    result = export_docx_to_pdf(
        args.docx,
        args.pdf,
        max_pages=args.max_pages,
        render_dir=args.render_dir,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["exported"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
