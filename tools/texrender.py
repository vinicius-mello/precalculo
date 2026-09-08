#!/usr/bin/env python3
"""Renderiza a árvore produzida por texparse.py em HTML.

Matemática ($...$) e a maioria dos comandos de texto (\\textbf, \\emph,
\\underline, \\href, \\footnote) são convertidos para HTML; o restante do
comando LaTeX que não reconhecemos é deixado como texto (raro neste corpus).
"""
import html
import re

INLINE_MATH_RE = re.compile(r"(?<!\\)\$(.+?)(?<!\\)\$", re.S)
DISPLAY_MATH_RE = re.compile(r"\\\[(.+?)\\\]", re.S)
MBOX_RE = re.compile(r"\\mbox\b")
ESCAPED_BRACE_RE = re.compile(r"\\([{}])")

TEXT_CMDS = [
    (re.compile(r"\\textbf\{([^{}]*)\}"), r"<strong>\1</strong>"),
    (re.compile(r"\\textit\{([^{}]*)\}"), r"<em>\1</em>"),
    (re.compile(r"\\emph\{([^{}]*)\}"), r"<em>\1</em>"),
    (re.compile(r"\\underline\{([^{}]*)\}"), r"<u>\1</u>"),
]

BRACED = r"(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*"
HREF_RE = re.compile(r"\\href\{([^{}]*)\}\{(" + BRACED + r")\}")
FOOTNOTE_RE = re.compile(r"\\footnote\{((?:[^{}]|\{[^{}]*\})*)\}")
INDEX_RE = re.compile(r"\\index\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}")
LABEL_RE = re.compile(r"\\label\{([^{}]*)\}")
REF_RE = re.compile(r"\\(ref|pageref)\{([^{}]*)\}")
HSPACE_RE = re.compile(r"\\[hv]space\*?\{[^{}]*\}")
DASH_RE = re.compile(r"~")
VPHANTOM_RE = re.compile(r"\\v?phantom\{[^{}]*\}")
INCLUDEGRAPHICS_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^{}]*)\}")
CENTERLINE_RE = re.compile(r"\\centerline\{(" + BRACED + r")\}")
BF_GROUP_RE = re.compile(r"\{\\bf\s+([^{}]*)\}")
BOLDMATH_RE = re.compile(r"\\boldmath\{([^{}]*)\}")
TEXTCENT_RE = re.compile(r"\\textcent\b")
LDOTS_RE = re.compile(r"\\l?dots\b")


def protect_math(text):
    """Extrai trechos de matemática para não sofrerem escape de HTML nem
    substituição de comandos de texto; devolve (texto_com_marcadores, lista)."""
    spans = []

    def repl(m):
        # KaTeX não reconhece \mbox; \text tem a mesma sintaxe e cobre os
        # usos deste corpus (rótulos de texto simples, às vezes com $...$
        # aninhado, que \text também aceita).
        span = MBOX_RE.sub(r"\\text", m.group(0))
        spans.append(span)
        return f"\x00MATH{len(spans) - 1}\x00"

    text = DISPLAY_MATH_RE.sub(repl, text)
    text = INLINE_MATH_RE.sub(repl, text)
    return text, spans


def restore_math(text, spans):
    for i, s in enumerate(spans):
        text = text.replace(f"\x00MATH{i}\x00", s)
    return text


def render_text(raw, ctx):
    text, math_spans = protect_math(raw)

    text = INDEX_RE.sub("", text)

    def label_repl(m):
        ctx["anchors"].add(m.group(1))
        return f'<a id="{html.escape(m.group(1))}"></a>'

    text = LABEL_RE.sub(label_repl, text)

    def ref_repl(m):
        kind, label = m.groups()
        target = ctx["resolve_ref"](label) if ctx.get("resolve_ref") else None
        if target is None:
            return "&#8203;"
        href, display = target
        return f'<a class="xref" href="{html.escape(href)}">{html.escape(display)}</a>'

    text = REF_RE.sub(ref_repl, text)

    def href_repl(m):
        url, label = m.groups()
        for cmd_re, cmd_html in TEXT_CMDS:
            label = cmd_re.sub(cmd_html, label)
        return f'<a href="{html.escape(url)}" target="_blank" rel="noopener">{label}</a>'

    text = HREF_RE.sub(href_repl, text)

    fn_counter = ctx.setdefault("fn_counter", [0])

    def fn_repl(m):
        body, fn_spans = protect_math(m.group(1))
        body = HREF_RE.sub(href_repl, body)
        for cmd_re, cmd_html in TEXT_CMDS:
            body = cmd_re.sub(cmd_html, body)
        body = restore_math(body, fn_spans)
        return (
            f'<sup class="fnref" tabindex="0">*<span class="fnpop">{body}</span></sup>'
        )

    text = FOOTNOTE_RE.sub(fn_repl, text)
    text = HSPACE_RE.sub(" ", text)

    def img_repl(m):
        prefix = ctx.get("asset_prefix", "")
        path = m.group(1).replace("figuras/fotos/", f"{prefix}assets/fotos/")
        return f'<img class="photo" src="{html.escape(path)}" loading="lazy" alt="Foto">'

    text = INCLUDEGRAPHICS_RE.sub(img_repl, text)
    text = CENTERLINE_RE.sub(lambda m: f'<div class="center">{m.group(1)}</div>', text)
    text = VPHANTOM_RE.sub("", text)
    text = TEXTCENT_RE.sub("&cent;", text)
    text = LDOTS_RE.sub("&hellip;", text)
    text = BF_GROUP_RE.sub(r"<strong>\1</strong>", text)
    text = BOLDMATH_RE.sub(r"<strong>\1</strong>", text)

    # escape remaining raw text but not our already-built tags: do command
    # substitution first (on unescaped text), then escape plain text runs.
    for cmd_re, cmd_html in TEXT_CMDS:
        text = cmd_re.sub(cmd_html, text)

    text = text.replace("``", "&ldquo;").replace("''", "&rdquo;")
    text = ESCAPED_BRACE_RE.sub(r"\1", text)
    text = DASH_RE.sub("&nbsp;", text)
    text = text.replace("\\\\", "<br>")
    text = re.sub(r"\n\s*\n", "</p><p>", text)

    text = restore_math(text, math_spans)
    return text


SHORTSTACK_RE = re.compile(r"\\shortstack\{((?:[^{}]|\{[^{}]*\})*)\}")
HLINE_RE = re.compile(r"\\hline")


def render_table(env_node, ctx):
    parts = []
    for child in env_node.children:
        if child.kind == "text":
            t = HLINE_RE.sub("", child.value)
            t = SHORTSTACK_RE.sub(lambda m: m.group(1).replace("\\\\", "<br>"), t)
            parts.append(t)
        elif child.kind == "fig":
            chap = ctx["chapter"]
            prefix = ctx.get("asset_prefix", "")
            parts.append(
                f'<img class="fig-inline" src="{prefix}assets/fig/{chap}-{child.fignum}.svg" loading="lazy" alt="Gráfico">'
            )
        else:
            parts.append(render_node(child, ctx))
    combined = "".join(parts)
    rows = combined.split("\\\\")
    html_rows = []
    for row in rows:
        cells = row.split("&")
        if all(c.strip() == "" for c in cells):
            continue
        tds = "".join(f"<td>{render_text(c, ctx)}</td>" for c in cells)
        html_rows.append(f"<tr>{tds}</tr>")
    return '<div class="tbl-wrap"><table class="tbl">' + "".join(html_rows) + "</table></div>"


def render_children(children, ctx):
    out = []
    for c in children:
        out.append(render_node(c, ctx))
    return "".join(out)


def render_node(node, ctx):
    if node.kind == "text":
        return render_text(node.value, ctx)
    if node.kind == "fig":
        chap = ctx["chapter"]
        prefix = ctx.get("asset_prefix", "")
        return (
            f'<figure class="mfpic"><img src="{prefix}assets/fig/{chap}-{node.fignum}.svg" '
            f'loading="lazy" alt="Gráfico"></figure>'
        )
    if node.kind == "counterop":
        return ""
    if node.kind == "item":
        num = getattr(node, "num", None)
        is_top = getattr(node, "top", False)
        inner = render_children(node.children, ctx)
        ans_node = ctx.get("answers", {}).get(num) if (is_top and num) else None
        if ans_node is not None:
            actx = dict(ctx)
            answer_html = render_children(ans_node.children, actx)
            return (
                f'<li id="ex-{num}" value="{num}" class="has-answer">'
                f'<div class="ex-row"><div class="ex-body">{inner}</div>'
                f'<span class="ans-badge" tabindex="0" role="button" '
                f'aria-pressed="false" aria-label="Mostrar resposta">resposta</span></div>'
                f'<div class="ans-pop">{answer_html}</div></li>'
            )
        if is_top and num:
            return f'<li id="ex-{num}" value="{num}"><div class="ex-body">{inner}</div></li>'
        return f"<li>{inner}</li>"
    if node.kind == "env":
        if node.name in ("tabular", "tabular*", "supertabular"):
            return render_table(node, ctx)
        inner = render_children(node.children, ctx)
        if node.name == "enumerate":
            is_top = any(getattr(c, "top", False) for c in node.children if c.kind == "item")
            cls = "exlist toplevel" if is_top else "exlist"
            return f'<ol class="{cls}">{inner}</ol>'
        if node.name == "itemize":
            return f"<ul>{inner}</ul>"
        if node.name == "center":
            return f'<div class="center">{inner}</div>'
        return inner  # multicols e afins: apenas achata
    return ""


def wrap_paragraphs(html_fragment):
    return f"<p>{html_fragment}</p>" if html_fragment.strip() else ""
