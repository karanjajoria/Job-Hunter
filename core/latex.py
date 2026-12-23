"""LaTeX resume support: safety checks, compilation (tectonic / pdflatex / optional remote), prompt helpers."""
import os, re, shutil, subprocess, tempfile
from pathlib import Path
import requests

MAX_TEMPLATE = 60_000
# Primitives that can read/write files or run programs. A template or AI output containing them is refused.
BLOCK = re.compile(r"\\(?:write18|immediate|openin|openout|read|newwrite|write|directlua|luaexec|catcode|pdfshellescape|ShellEscape)(?![A-Za-z])"
                   r"|\\(?:input|include|includegraphics|InputIfFileExists|lstinputlisting|verbatiminput)\s*\{[^}]*(?:/|\\|\.\.)"
                   r"|\\usepackage(?:\[[^\]]*\])?\{[^}]*(?:shellesc|minted|pythontex|catchfile|verbatimbox|spverbatim)[^}]*\}|\^\^", re.I)
SMART = {"\u2019": "'", "\u2018": "`", "\u201c": "``", "\u201d": "''", "\u2013": "--", "\u2014": "---",
         "\u2026": "...", "\u00a0": "~", "\u2022": "-", "\u200b": ""}


def check_safe(tex):
    m = BLOCK.search(tex)
    if m:
        raise ValueError(f"The LaTeX contains a command that is not allowed for security reasons: {m.group(0)[:40]!r}")


def check_template(tex):
    if len(tex) > MAX_TEMPLATE:
        raise ValueError("Template is too large (limit 60 KB).")
    for need in ("\\documentclass", "\\begin{document}", "\\end{document}"):
        if need not in tex:
            raise ValueError(f"The template must contain {need}. Paste the complete .tex file.")
    check_safe(tex)


def normalize(tex):
    for a, b in SMART.items():
        tex = tex.replace(a, b)
    return tex


def compiler():
    c = next((c for c in ("tectonic", "pdflatex") if shutil.which(c)), None)
    return c or ("remote" if os.getenv("LATEX_REMOTE") == "1" else None)


def _summary(log):
    lines = log.splitlines(); out = []
    for i, l in enumerate(lines):
        if l.startswith("!") or "error:" in l.lower():
            out += lines[i:i + 3]
    return "\n".join(out[:12]) or "\n".join(lines[-12:])


def compile_pdf(tex):
    """Returns (ok, pdf_bytes_or_None, message). message is a short error summary when not ok."""
    check_safe(tex); exe = compiler()
    if not exe:
        return False, None, "no-compiler"
    if exe == "remote":   # opt-in: sends the resume text to texlive.net
        try:
            r = requests.post("https://texlive.net/cgi-bin/latexcgi", timeout=90,
                              files={"filecontents[]": (None, tex), "filename[]": (None, "document.tex"),
                                     "engine": (None, "pdflatex"), "return": (None, "pdf")})
            if r.headers.get("content-type", "").startswith("application/pdf"):
                return True, r.content, ""
            return False, None, _summary(r.text[-4000:])
        except Exception as e:
            return False, None, f"remote compile failed: {type(e).__name__}"
    with tempfile.TemporaryDirectory() as d:
        Path(d, "resume.tex").write_text(tex, encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", d) if exe == "tectonic" else d,
               "LANG": "C.UTF-8", "openin_any": "p", "openout_any": "p", "TEXMFOUTPUT": d}   # paranoid file access: cwd only
        cmd = (["tectonic", "-X", "compile", "--untrusted", "resume.tex"] if exe == "tectonic" else
               ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "resume.tex"])
        try:
            r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True, timeout=150)
        except subprocess.TimeoutExpired:
            return False, None, "LaTeX compile timed out"
        pdf = Path(d, "resume.pdf")
        if r.returncode == 0 and pdf.exists():
            return True, pdf.read_bytes(), ""
        logf = Path(d, "resume.log")
        log = logf.read_text(errors="ignore") if logf.exists() else r.stdout + r.stderr
        return False, None, _summary(log)


SYSTEM_TEX = (
    "You tailor a candidate's LaTeX resume to one job. You receive the candidate's TEMPLATE (a full .tex file), "
    "CANDIDATE FACTS and the JOB. Output ONLY the document body: everything from \\begin{document} to \\end{document} inclusive. "
    "Do NOT output the preamble. RULES: (1) Use only commands, environments and macros already defined or used in the template; "
    "do not define new ones and do not add packages. (2) Keep the template's section structure and formatting style. "
    "(3) Facts (employers, titles, dates, degrees, skills, numbers) must come only from CANDIDATE FACTS or from real details already in the "
    "template; never invent any. If the template contains placeholder/sample data, replace it with the candidate's real data. "
    "(4) Reorder and reword bullets and the skills list to emphasise relevance to the job, mirroring job keywords only where truthful. "
    "(5) Keep the same length (a one-page template stays one page). (6) Escape LaTeX special characters in text: & % $ # _ { } ~ ^ \\. "
    "(7) Plain LaTeX only: no markdown, no code fences, no commentary. "
    "After \\end{document}, on a new line, write ---COVER--- followed by a 100-word plain-text cover note.")


def split_body(out):
    """Extract the \\begin{document}...\\end{document} block and the cover note from the model's reply."""
    body, _, cover = out.partition("---COVER---")
    body = re.sub(r"^```[a-z]*\s*|\s*```\s*$", "", body.strip(), flags=re.M).strip()
    j = body.rfind("\\end{document}")
    if j == -1:
        raise RuntimeError("The AI did not return a complete LaTeX body (\\end{document} missing). Try again or choose a stronger model.")
    body = body[: j + len("\\end{document}")]
    i = body.find("\\begin{document}")
    return (body[i:] if i != -1 else "\\begin{document}\n" + body), cover.strip()
