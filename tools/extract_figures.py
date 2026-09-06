#!/usr/bin/env python3
"""Extrai cada bloco \\begin{mfpic}...\\end{mfpic} dos capítulos e o renderiza,
via um documento LaTeX 'standalone' isolado, como um SVG recortado (curva +
rótulos de texto, que só existem quando o LaTeX processa o bloco por completo
-- os arquivos .N brutos em figuras/gerado/ não têm texto).

Uso: python3 tools/extract_figures.py [--only Capitulo1,Capitulo2]
"""
import re
import os
import sys
import glob
import shutil
import subprocess
import concurrent.futures

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAPITULOS = os.path.join(ROOT, "capitulos")
GERADO = os.path.join(ROOT, "figuras", "gerado")
WORKDIR = "/tmp/precalculo_figbuild"
OUTDIR = os.path.join(ROOT, "site_build", "assets", "fig")

MFPIC_RE = re.compile(r"\\begin\{mfpic\}.*?\\end\{mfpic\}", re.S)

def strip_comments(text):
    """Remove comentários LaTeX (% não escapado até o fim da linha)."""
    out_lines = []
    for line in text.split("\n"):
        i = 0
        cut = None
        while i < len(line):
            if line[i] == "\\":
                i += 2
                continue
            if line[i] == "%":
                cut = i
                break
            i += 1
        out_lines.append(line if cut is None else line[:cut])
    return "\n".join(out_lines)

TEMPLATE = r"""\documentclass[preview,border=2pt]{{standalone}}
\usepackage[T1]{{fontenc}}
\usepackage[metapost,truebbox]{{mfpic}}
\usepackage{{amsmath,amssymb}}
\begin{{document}}
\mfpicnumber{{{n}}}
\opengraphsfile{{{chapter}}}
{block}
\end{{document}}
"""


def find_chapter_files(only=None):
    files = sorted(glob.glob(os.path.join(CAPITULOS, "*", "*_ex.tex")))
    if only:
        files = [f for f in files if os.path.splitext(os.path.basename(f))[0][:-3] in only]
    return files


def chapter_name(path):
    return os.path.splitext(os.path.basename(path))[0][:-3]  # strip "_ex"


def render_one(chapter, n, block):
    texname = f"{chapter}-{n}"
    texpath = os.path.join(WORKDIR, texname + ".tex")
    with open(texpath, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.format(n=n, chapter=chapter, block=block))
    r = subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", texname + ".tex"],
        cwd=WORKDIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    pdfpath = os.path.join(WORKDIR, texname + ".pdf")
    if r.returncode != 0 or not os.path.exists(pdfpath):
        return (chapter, n, False, r.stdout.decode("utf-8", "replace")[-2000:])
    svgpath = os.path.join(OUTDIR, texname + ".svg")
    r2 = subprocess.run(["pdf2svg", pdfpath, svgpath], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r2.returncode != 0 or not os.path.exists(svgpath):
        return (chapter, n, False, "pdf2svg failed: " + r2.stdout.decode("utf-8", "replace"))
    return (chapter, n, True, None)


def main():
    only = None
    if len(sys.argv) > 1 and sys.argv[1] == "--only":
        only = set(sys.argv[2].split(","))

    if os.path.exists(WORKDIR):
        shutil.rmtree(WORKDIR)
    os.makedirs(WORKDIR)
    os.makedirs(OUTDIR, exist_ok=True)

    # Symlink every existing generated figure piece (ChapterName.N) into the
    # scratch work directory so \opengraphsfile can find it locally.
    for f in glob.glob(os.path.join(GERADO, "*")):
        base = os.path.basename(f)
        if re.match(r".+\.\d+$", base):
            os.symlink(f, os.path.join(WORKDIR, base))

    jobs = []
    for path in find_chapter_files(only):
        chapter = chapter_name(path)
        with open(path, encoding="utf-8") as f:
            content = strip_comments(f.read())
        blocks = MFPIC_RE.findall(content)
        for i, block in enumerate(blocks, start=1):
            jobs.append((chapter, i, block))

    print(f"{len(jobs)} figuras a renderizar...")
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for chapter, n, ok, err in ex.map(lambda j: render_one(*j), jobs):
            if not ok:
                failures.append((chapter, n, err))
                print(f"FALHA {chapter}.{n}")

    print(f"OK: {len(jobs) - len(failures)}/{len(jobs)}")
    if failures:
        print("\n--- Falhas ---")
        for chapter, n, err in failures:
            print(f"\n=== {chapter}.{n} ===")
            print(err)


if __name__ == "__main__":
    main()
