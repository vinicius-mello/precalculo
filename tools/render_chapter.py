#!/usr/bin/env python3
import sys
import html as htmlmod

sys.path.insert(0, "tools")
from texparse import strip_comments, strip_preamble_noise, replace_figs, parse, number_items
from texrender import render_children

PAGE_TMPL = """<!doctype html>
<html lang="pt-br"><head><meta charset="utf-8">
<title>{title}</title>
<script defer src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.js"></script>
<script defer src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/contrib/auto-render.min.js"></script>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.css">
<link rel="stylesheet" href="assets/style.css">
</head><body>
<main class="chapter">
<h1>{title}</h1>
<div class="exlist-wrap">
<h2>Exercícios</h2>
{exercises}
</div>
<div class="exlist-wrap">
<h2>Respostas</h2>
{answers}
</div>
</main>
<script>
document.addEventListener('DOMContentLoaded', function() {{
  renderMathInElement(document.body, {{delimiters: [{{left:'$', right:'$', display:false}}]}});
}});
</script>
</body></html>
"""


def build(path, chapter_slug):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    text = strip_comments(text)
    text = strip_preamble_noise(text)
    text, nfigs = replace_figs(text)

    if "\\subsection*{Respostas}" in text:
        ex_text, ans_text = text.split("\\subsection*{Respostas}", 1)
    else:
        ex_text, ans_text = text, ""

    ctx = {"chapter": chapter_slug, "anchors": set(), "fn_counter": [0]}
    ex_root = parse(ex_text)
    number_items(ex_root)
    ex_html = render_children(ex_root.children, ctx)

    ans_html = ""
    if ans_text:
        ans_root = parse(ans_text)
        number_items(ans_root)
        ans_html = render_children(ans_root.children, ctx)

    return PAGE_TMPL.format(title=htmlmod.escape(chapter_slug), exercises=ex_html, answers=ans_html)


if __name__ == "__main__":
    path = sys.argv[1]
    slug = sys.argv[2]
    out = build(path, slug)
    outpath = sys.argv[3] if len(sys.argv) > 3 else "site_build/_test.html"
    with open(outpath, "w", encoding="utf-8") as f:
        f.write(out)
    print("wrote", outpath)
