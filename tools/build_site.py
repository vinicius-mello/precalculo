#!/usr/bin/env python3
"""Orquestra a geração completa do site: lê a estrutura de Precalculo.tex,
resolve rótulos/referências cruzadas em todo o livro, casa cada exercício com
sua resposta (para o recurso de revelar ao passar o mouse) e escreve as
páginas HTML finais em site_build/."""
import glob
import html
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from texparse import strip_comments, strip_preamble_noise, replace_figs, parse, number_items
import texrender as R

MASTER = os.path.join(ROOT, "Precalculo.tex")
OUT = os.path.join(ROOT, "site_build")
CHAPTERS_HTML = os.path.join(OUT, "chapters")

PART_RE = re.compile(r"\\part\{([^{}]*)\}")
CHAPTER_RE = re.compile(
    r"\\chapter\{(?P<title>[^{}]*)\}\s*"
    r"\\label\{(?P<label>[^{}]*)\}\s*"
    r"\\begin\{resumo\}(?P<resumo>.*?)\\end\{resumo\}\s*"
    r"\\input\{capitulos/[^/]+/(?P<slug>\w+)_ex\}",
    re.S,
)


def parse_master():
    with open(MASTER, encoding="utf-8") as f:
        text = f.read()
    part_matches = list(PART_RE.finditer(text))
    parts = []
    for i, pm in enumerate(part_matches):
        start = pm.end()
        end = part_matches[i + 1].start() if i + 1 < len(part_matches) else len(text)
        chapters = []
        for cm in CHAPTER_RE.finditer(text[start:end]):
            chapters.append(
                {
                    "title": cm.group("title").strip(),
                    "label": cm.group("label").strip(),
                    "resumo": cm.group("resumo").strip(),
                    "slug": cm.group("slug").strip(),
                }
            )
        parts.append({"title": pm.group(1).strip(), "chapters": chapters})
    return parts


def flatten(parts):
    chapters = []
    n = 0
    for part_i, part in enumerate(parts):
        for ch in part["chapters"]:
            n += 1
            chapters.append({**ch, "num": n, "part_num": part_i + 1, "part_title": part["title"]})
    return chapters


class Chapter:
    pass


def load_chapter_source(slug):
    path = glob.glob(os.path.join(ROOT, "capitulos", "*", f"{slug}_ex.tex"))[0]
    with open(path, encoding="utf-8") as f:
        text = f.read()
    text = strip_comments(text)
    text = strip_preamble_noise(text)
    text, nfigs = replace_figs(text)
    if "\\subsection*{Respostas}" in text:
        ex_text, ans_text = text.split("\\subsection*{Respostas}", 1)
    else:
        ex_text, ans_text = text, ""
    ex_root = parse(ex_text)
    number_items(ex_root)
    ans_root = parse(ans_text) if ans_text else None
    if ans_root is not None:
        number_items(ans_root)
    return ex_root, ans_root


def collect_top_items(root):
    """Retorna [(num, item_node), ...] para os \\item de nível superior
    (aqueles numerados diretamente pelo registrador global, não sub-itens)."""
    out = []

    def walk(children, top):
        for c in children:
            if c.kind == "env" and c.name == "enumerate":
                walk(c.children, top)
            elif c.kind == "item" and top:
                out.append((getattr(c, "num", None), c))
                walk(c.children, False)
            elif c.kind == "item":
                walk(c.children, False)

    def top_walk(children, inside_item):
        for c in children:
            if c.kind == "env" and c.name == "enumerate" and not inside_item:
                walk(c.children, True)
            elif c.kind == "env":
                top_walk(c.children, inside_item)
            elif c.kind == "item":
                top_walk(c.children, True)

    top_walk(root.children, False)
    return [(n, node) for n, node in out if n is not None]


LABEL_SCAN_RE = re.compile(r"\\label\{([^{}]*)\}")


def collect_labels(item_node, num, chapter_slug, registry):
    def walk(node):
        if node.kind == "text":
            for m in LABEL_SCAN_RE.finditer(node.value):
                registry[m.group(1)] = (chapter_slug, num)
        for c in node.children:
            walk(c)

    walk(item_node)


def main():
    if os.path.exists(CHAPTERS_HTML):
        shutil.rmtree(CHAPTERS_HTML)
    os.makedirs(CHAPTERS_HTML)
    os.makedirs(os.path.join(OUT, "assets"), exist_ok=True)

    parts = parse_master()
    chapters = flatten(parts)
    by_slug = {c["slug"]: c for c in chapters}

    # ---- Passo 1: parse de todos os capítulos + registro global de labels ----
    label_registry = {}   # label -> (chapter_slug, exercise_num)
    chapter_label_registry = {c["label"]: c for c in chapters}  # label de capítulo -> info
    parsed = {}  # slug -> (ex_root, ans_root, ex_items, ans_by_num)

    for c in chapters:
        ex_root, ans_root = load_chapter_source(c["slug"])
        ex_items = collect_top_items(ex_root)
        for num, node in ex_items:
            collect_labels(node, num, c["slug"], label_registry)
        ans_by_num = {}
        if ans_root is not None:
            for num, node in collect_top_items(ans_root):
                ans_by_num[num] = node
        parsed[c["slug"]] = (ex_root, ans_root, ex_items, ans_by_num)

    # ---- Passo 2: renderizar cada capítulo, resolvendo \ref/\pageref ----
    def resolve_ref(label):
        if label in chapter_label_registry:
            info = chapter_label_registry[label]
            return (f'{info["slug"]}.html', str(info["num"]))
        if label in label_registry:
            slug, num = label_registry[label]
            return (f"{slug}.html#ex-{num}", str(num))
        return None

    for c in chapters:
        ex_root, ans_root, ex_items, ans_by_num = parsed[c["slug"]]
        ctx = {
            "chapter": c["slug"],
            "anchors": set(),
            "fn_counter": [0],
            "resolve_ref": resolve_ref,
            "answers": ans_by_num,
            "asset_prefix": "../",
        }
        body = render_exercise_list(ex_items, ctx)
        page = render_chapter_page(c, chapters, body)
        with open(os.path.join(CHAPTERS_HTML, f"{c['slug']}.html"), "w", encoding="utf-8") as f:
            f.write(page)

    write_index(parts, chapters)
    copy_assets()
    print(f"{len(chapters)} capítulos gerados em {CHAPTERS_HTML}")


def render_exercise_list(ex_items, ctx):
    out = ['<ol class="exlist toplevel">']
    for num, node in ex_items:
        inner = R.render_children(node.children, ctx)
        answer_html = ""
        ans_node = ctx["answers"].get(num)
        if ans_node is not None:
            actx = dict(ctx)
            answer_html = R.render_children(ans_node.children, actx)
        if answer_html.strip():
            out.append(
                f'<li id="ex-{num}" value="{num}" class="has-answer">'
                f'<div class="ex-row">'
                f'<div class="ex-body">{inner}</div>'
                f'<span class="ans-badge" tabindex="0" role="button" '
                f'aria-label="Mostrar resposta">resposta</span>'
                f"</div>"
                f'<div class="ans-pop">{answer_html}</div>'
                f"</li>"
            )
        else:
            out.append(f'<li id="ex-{num}" value="{num}"><div class="ex-body">{inner}</div></li>')
    out.append("</ol>")
    return "".join(out)


def render_chapter_page(c, chapters, body):
    idx = c["num"] - 1
    prev_c = chapters[idx - 1] if idx > 0 else None
    next_c = chapters[idx + 1] if idx + 1 < len(chapters) else None
    nav = '<nav class="chapnav">'
    nav += (
        f'<a href="{prev_c["slug"]}.html">&larr; {html.escape(prev_c["title"])}</a>'
        if prev_c
        else "<span></span>"
    )
    nav += '<a href="../index.html">Sumário</a>'
    nav += (
        f'<a href="{next_c["slug"]}.html">{html.escape(next_c["title"])} &rarr;</a>'
        if next_c
        else "<span></span>"
    )
    nav += "</nav>"
    resumo_ctx = {"chapter": c["slug"], "anchors": set(), "fn_counter": [0], "resolve_ref": None}
    resumo_html = R.render_text(c["resumo"], resumo_ctx)
    return TPL_CHAPTER.format(
        title=html.escape(c["title"]),
        num=c["num"],
        part_title=html.escape(c["part_title"]),
        resumo=resumo_html,
        nav=nav,
        body=body,
    )


def write_index(parts, chapters):
    sections = []
    n = 0
    for part in parts:
        items = []
        for ch in part["chapters"]:
            n += 1
            items.append(f'<li><a href="chapters/{ch["slug"]}.html"><span class="n">{n}</span> {html.escape(ch["title"])}</a></li>')
        sections.append(f'<section class="part"><h2>{html.escape(part["title"])}</h2><ol class="chlist">{"".join(items)}</ol></section>')
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(TPL_INDEX.format(sections="".join(sections)))


def copy_assets():
    # as figuras mfpic já foram geradas por extract_figures.py em site_build/assets/fig
    fotos_src = os.path.join(ROOT, "figuras", "fotos")
    fotos_dst = os.path.join(OUT, "assets", "fotos")
    if os.path.exists(fotos_dst):
        shutil.rmtree(fotos_dst)
    for sub in os.listdir(fotos_src):
        subsrc = os.path.join(fotos_src, sub)
        if os.path.isdir(subsrc):
            shutil.copytree(subsrc, os.path.join(fotos_dst, sub))
    for name in ("style.css", "app.js"):
        src = os.path.join(ROOT, "tools", "static", name)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(OUT, "assets", name))


TPL_CHAPTER = """<!doctype html>
<html lang="pt-br"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — Exercícios de Pré-Cálculo</title>
<link rel="stylesheet" href="../assets/style.css">
<script defer src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.js"></script>
<script defer src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/contrib/auto-render.min.js"></script>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.css">
</head><body>
<header class="site-head"><a href="../index.html" class="brand">Exercícios de Pré-Cálculo</a></header>
<main class="chapter">
<p class="crumb">{part_title}</p>
<h1><span class="chnum">{num}</span> {title}</h1>
<div class="resumo"><h2>Resumo do capítulo</h2><p>{resumo}</p></div>
{nav}
{body}
{nav}
</main>
<script src="../assets/app.js"></script>
<script>
document.addEventListener('DOMContentLoaded', function() {{
  renderMathInElement(document.body, {{delimiters: [
    {{left:'$', right:'$', display:false}},
    {{left:'\\\\[', right:'\\\\]', display:true}}
  ]}});
}});
</script>
</body></html>
"""

TPL_INDEX = """<!doctype html>
<html lang="pt-br"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Exercícios de Pré-Cálculo</title>
<link rel="stylesheet" href="assets/style.css">
</head><body>
<header class="site-head"><a href="index.html" class="brand">Exercícios de Pré-Cálculo</a></header>
<main class="home">
<h1>Exercícios de Pré-Cálculo</h1>
<p class="lede">Tradução e adaptação, pelo Grupo do Pré-Cálculo/UFBA, dos exercícios do livro
<a href="http://stitz-zeager.com/" target="_blank" rel="noopener">Precalculus, 3rd Edition</a>
de Carl Stitz e Jeff Zeager (CC BY-NC-SA 3.0). Passe o mouse sobre <span class="ans-badge sample">resposta</span> em qualquer exercício para conferir a solução.</p>
{sections}
</main>
</body></html>
"""


if __name__ == "__main__":
    main()
