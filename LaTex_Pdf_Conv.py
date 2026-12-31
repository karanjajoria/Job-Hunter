#!/usr/bin/env python3
"""
docx_to_latex_pdf.py

Convert Word (.docx) files into PDFs using a LaTeX template.

Modes
  file       -> one .docx file
  folder     -> all .docx files in a folder (add --recursive for nested folders)
  subfolder  -> all .docx files inside each immediate sub-folder of a parent folder

Output PDFs keep the exact same base name as the source file (CV.docx -> CV.pdf).
By default each PDF is saved next to its source. Use --output-dir to collect them
elsewhere; the folder structure is preserved under that directory.

Template
  The template is a normal .tex file. Put a line containing  %%CONTENT%%  where the
  converted Word content should go. Anything above or below the marker (preamble,
  custom commands, header, footer) is kept. If the marker is missing, everything
  between \\begin{document} and \\end{document} is replaced and a warning is shown.

Word formatting that is converted
  Title style              -> centred name line
  Heading 1 / Heading 2    -> \\section{...}
  List / bulleted paragraph -> \\resumeItem{...} inside \\resumeItemListStart/End
  Other paragraphs         -> \\small{...} paragraphs
  Bold / italic runs       -> \\textbf / \\textit
  Tables                   -> one line per row, cells separated by " | "

Requirements
  pip install python-docx
  A LaTeX distribution providing pdflatex (TeX Live, MiKTeX, MacTeX).
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

MARKER = "%%CONTENT%%"

_LATEX_ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def esc(text: str) -> str:
    """Escape LaTeX special characters in plain text."""
    return "".join(_LATEX_ESCAPES.get(ch, ch) for ch in text)


def runs_to_latex(par: Paragraph) -> str:
    """Convert a paragraph's runs to LaTeX, keeping bold and italic."""
    if not par.runs:
        return esc(par.text.strip())
    pieces = []
    for run in par.runs:
        text = run.text
        if not text:
            continue
        text = esc(text)
        if run.bold and run.italic:
            text = rf"\textbf{{\textit{{{text}}}}}"
        elif run.bold:
            text = rf"\textbf{{{text}}}"
        elif run.italic:
            text = rf"\textit{{{text}}}"
        pieces.append(text)
    result = "".join(pieces).strip()
    return result or esc(par.text.strip())


def is_bullet(par: Paragraph) -> bool:
    style = par.style.name.lower() if par.style is not None else ""
    if style.startswith("list"):
        return True
    p_pr = par._p.pPr
    return p_pr is not None and p_pr.numPr is not None


def iter_block_items(doc: Document):
    """Yield paragraphs and tables in the order they appear in the document."""
    body = doc.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            yield Paragraph(child, doc)
        elif tag == "tbl":
            yield Table(child, doc)


def docx_to_latex_body(docx_path: Path) -> str:
    """Build the LaTeX body (the content that replaces the template marker)."""
    doc = Document(str(docx_path))
    lines = []
    in_list = False

    def close_list():
        nonlocal in_list
        if in_list:
            lines.append(r"\resumeItemListEnd")
            in_list = False

    for block in iter_block_items(doc):
        if isinstance(block, Table):
            close_list()
            for row in block.rows:
                cells = []
                seen = set()
                for cell in row.cells:
                    if id(cell._tc) in seen:  # merged cells repeat
                        continue
                    seen.add(id(cell._tc))
                    if cell.text.strip():
                        cells.append(esc(cell.text.strip()))
                if cells:
                    lines.append(r"\small{" + " | ".join(cells) + r"}\par")
            continue

        text = block.text.strip()
        if not text:
            continue
        style = block.style.name.lower() if block.style is not None else ""

        if style == "title":
            close_list()
            lines.append(
                r"\begin{center}{\Large \scshape \textbf{" + esc(text) + r"}}\end{center}"
            )
        elif style.startswith("heading"):
            close_list()
            lines.append(r"\section{" + esc(text) + "}")
        elif is_bullet(block):
            if not in_list:
                lines.append(r"\resumeItemListStart")
                in_list = True
            lines.append(r"\resumeItem{" + runs_to_latex(block) + "}")
        else:
            close_list()
            lines.append(r"\small{" + runs_to_latex(block) + r"}\par")

    close_list()
    return "\n".join(lines)


def fill_template(template_text: str, body: str) -> str:
    """Insert the converted body into the template."""
    if MARKER in template_text:
        return template_text.replace(MARKER, body)

    begin = "\\begin{document}"
    end = "\\end{document}"
    if begin in template_text and end in template_text:
        print("  warning: no %%CONTENT%% marker; replacing the whole document body.")
        head, rest = template_text.split(begin, 1)
        _, tail = rest.split(end, 1)
        return head + begin + "\n" + body + "\n" + end + tail

    raise ValueError("Template has no %%CONTENT%% marker and no document environment.")


def compile_latex(tex_source: str, output_pdf: Path) -> None:
    """Compile LaTeX source to PDF with pdflatex and copy the result to output_pdf."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        tex_file = tmp_dir / "document.tex"
        tex_file.write_text(tex_source, encoding="utf-8")

        result = subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", tex_file.name],
            cwd=tmp_dir,
            capture_output=True,
            text=True,
        )
        pdf_file = tmp_dir / "document.pdf"
        if result.returncode != 0 or not pdf_file.exists():
            log_tail = "\n".join(result.stdout.splitlines()[-15:])
            raise RuntimeError(f"pdflatex failed:\n{log_tail}")

        output_pdf.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(pdf_file, output_pdf)


def collect_sources(mode: str, input_path: Path, recursive: bool) -> list:
    """Return the list of .docx files to convert, skipping Word lock files."""
    if mode == "file":
        if input_path.suffix.lower() != ".docx":
            raise ValueError(f"Not a .docx file: {input_path}")
        return [input_path]

    if not input_path.is_dir():
        raise ValueError(f"Not a folder: {input_path}")

    if mode == "folder":
        pattern = input_path.rglob("*.docx") if recursive else input_path.glob("*.docx")
        files = list(pattern)
    elif mode == "subfolder":
        files = []
        for sub in sorted(p for p in input_path.iterdir() if p.is_dir()):
            files.extend(sub.glob("*.docx"))
    else:
        raise ValueError(f"Unknown mode: {mode}")

    return sorted(f for f in files if not f.name.startswith("~$"))


def output_path_for(source: Path, base: Path, output_dir) -> Path:
    """Same name as the source with .pdf extension; keeps folder layout if output_dir is set."""
    if output_dir is None:
        return source.with_suffix(".pdf")
    relative_parent = source.parent.relative_to(base) if base in source.parents or source.parent == base else Path()
    return output_dir / relative_parent / (source.stem + ".pdf")


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert .docx files to PDF using a LaTeX template.")
    parser.add_argument("--mode", required=True, choices=["file", "folder", "subfolder"],
                        help="file: one .docx | folder: .docx files in a folder | subfolder: .docx files in each sub-folder")
    parser.add_argument("--input", required=True, type=Path,
                        help="Path to the .docx file (file mode) or the folder (folder/subfolder mode)")
    parser.add_argument("--template", required=True, type=Path, help="Path to the LaTeX template (.tex)")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="Optional output folder. Default: save each PDF next to its source.")
    parser.add_argument("--recursive", action="store_true",
                        help="folder mode only: also search nested sub-folders")
    args = parser.parse_args()

    if shutil.which("pdflatex") is None:
        print("error: pdflatex was not found. Install a LaTeX distribution (TeX Live, MiKTeX, MacTeX).")
        return 1
    if not args.template.is_file():
        print(f"error: template not found: {args.template}")
        return 1

    try:
        sources = collect_sources(args.mode, args.input, args.recursive)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1

    if not sources:
        print("No .docx files found.")
        return 1

    base = args.input if args.mode != "file" else args.input.parent
    template_text = args.template.read_text(encoding="utf-8")

    ok, failed = 0, []
    for src in sources:
        print(f"Converting {src} ...")
        try:
            body = docx_to_latex_body(src)
            tex = fill_template(template_text, body)
            out = output_path_for(src, base, args.output_dir)
            compile_latex(tex, out)
            print(f"  saved {out}")
            ok += 1
        except Exception as exc:  # keep going with the remaining files
            print(f"  failed: {exc}")
            failed.append(src)

    print(f"\nDone: {ok} converted, {len(failed)} failed.")
    for f in failed:
        print(f"  - {f}")
    return 0 if not failed else 2


if __name__ == "__main__":
    sys.exit(main())