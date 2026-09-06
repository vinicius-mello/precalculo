#!/usr/bin/env python3
"""Mini-parser de LaTeX especializado nos arquivos de exercícios deste livro.

Não é um parser de LaTeX genérico -- ele conhece exatamente o subconjunto de
comandos usado nestes 31 capítulos (enumerate/itemize/multicols/center/
tabular, \\item, \\setcounter/\\addtocounter para numeração de exercícios,
\\begin{mfpic}, \\href, \\footnote, \\label/\\ref, \\index, math $...$).
"""
import re


def strip_comments(text):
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


MFPIC_RE = re.compile(r"\\begin\{mfpic\}.*?\\end\{mfpic\}", re.S)

ENV_NAMES = "itemize|enumerate|center|flushleft|flushright|tabular\\*?|supertabular|multicols"

PREAMBLE_STRIP_RE = re.compile(
    r"\\mfpicnumber\{[^{}]*\}"
    r"|\\opengraphsfile\{[^{}]*\}"
    r"|\\closegraphsfile\b"
    r"|\\setcounter\{footnote\}\{[^{}]*\}"
    r"|\\enlargethispage\*?\{[^{}]*\}"
    r"|\\hspace\*?\{[^{}]*\}"
    r"|\\vspace\*?\{[^{}]*\}"
    r"|\\(hfill|vfill|raggedcolumns|raggedright|centering|pagebreak|newpage|clearpage"
    r"|columnbreak|smallskip|medskip|bigskip|noindent|phantomsection"
    r"|normalsize|scriptsize|tiny|small|footnotesize|large|Large)\b"
)


def strip_preamble_noise(text):
    return PREAMBLE_STRIP_RE.sub("", text)

TOKEN_RE = re.compile(
    r"\\begin\{(?P<begenv>" + ENV_NAMES + r")\}(?P<beginargs>(?:\s*\{[^{}]*\}|\s*\[[^\[\]]*\])*)"
    r"|\\end\{(?P<endenv>" + ENV_NAMES + r")\}"
    r"|(?P<item>\\item\b)"
    r"|\\setcounter\{(?P<sc_name>\w+)\}\{(?P<sc_val>\\value\{\w+\}|-?\d+)\}"
    r"|\\addtocounter\{(?P<ac_name>\w+)\}\{(?P<ac_val>\\value\{\w+\}|-?\d+)\}"
    r"|@@FIG(?P<fignum>\d+)@@"
)

VALUE_RE = re.compile(r"\\value\{(\w+)\}")


class Node:
    __slots__ = ("kind", "name", "args", "value", "fignum", "sc", "children", "num", "top")

    def __init__(self, kind, **kw):
        self.kind = kind
        self.name = kw.get("name")
        self.args = kw.get("args")
        self.value = kw.get("value")
        self.fignum = kw.get("fignum")
        self.sc = kw.get("sc")  # (target, op, val) for counterop
        self.children = []

    def __repr__(self):
        return f"Node({self.kind},{self.name or self.value!r})"


def replace_figs(text):
    """Troca cada bloco mfpic por um marcador numerado @@FIGn@@, em ordem."""
    counter = [0]

    def repl(_m):
        counter[0] += 1
        return f"@@FIG{counter[0]}@@"

    return MFPIC_RE.sub(repl, text), counter[0]


def parse(text):
    """Constrói uma árvore de Node a partir do texto (já sem comentários,
    com blocos mfpic já substituídos por @@FIGn@@)."""
    root = Node("root")
    stack = [root]

    def pop_item_if_any():
        if stack[-1].kind == "item":
            stack.pop()

    pos = 0
    for m in TOKEN_RE.finditer(text):
        pre = text[pos : m.start()]
        if pre:
            stack[-1].children.append(Node("text", value=pre))
        pos = m.end()

        if m.group("begenv"):
            node = Node("env", name=m.group("begenv"), args=m.group("beginargs") or "")
            stack[-1].children.append(node)
            stack.append(node)
        elif m.group("endenv"):
            pop_item_if_any()
            name = m.group("endenv")
            for i in range(len(stack) - 1, -1, -1):
                if stack[i].kind == "env" and stack[i].name == name:
                    del stack[i + 1 :]
                    stack.pop()
                    break
        elif m.group("item"):
            pop_item_if_any()
            node = Node("item")
            stack[-1].children.append(node)
            stack.append(node)
        elif m.group("sc_name") is not None:
            pop_item_if_any()
            val = m.group("sc_val")
            sym = VALUE_RE.match(val)
            val = ("ref", sym.group(1)) if sym else ("lit", int(val))
            stack[-1].children.append(Node("counterop", sc=(m.group("sc_name"), "set", val)))
        elif m.group("ac_name") is not None:
            pop_item_if_any()
            val = m.group("ac_val")
            sym = VALUE_RE.match(val)
            val = ("ref", sym.group(1)) if sym else ("lit", int(val))
            stack[-1].children.append(Node("counterop", sc=(m.group("ac_name"), "add", val)))
        elif m.group("fignum") is not None:
            stack[-1].children.append(Node("fig", fignum=int(m.group("fignum"))))

    tail = text[pos:]
    if tail:
        stack[-1].children.append(Node("text", value=tail))
    return root


def number_items(root):
    """Percorre a árvore atribuindo números absolutos aos \\item de cada
    enumerate de nível superior (respeitando \\setcounter{enumi}{\\value{HW}}
    e \\addtocounter{enumi}{N}, que persistem num registrador global -- ele
    é o que gera os "saltos" intencionais do gabarito). Um enumerate
    encontrado dentro de um \\item (sub-itens a,b,c) é tratado como aninhado:
    recebe numeração local própria (1,2,3,...), independente do registrador
    global.  `node.num` é setado em cada Node kind='item' numerado.
    """
    registers = {"HW": 0, "enumi": 0}

    def resolve(regs, val):
        kind, v = val
        return regs.get(v, 0) if kind == "ref" else v

    def apply_counterop(regs, sc):
        target, op, val = sc
        cur = regs.get(target, 0)
        regs[target] = resolve(regs, val) if op == "set" else cur + resolve(regs, val)

    def process_enumerate(children, regs, top):
        for child in children:
            if child.kind == "counterop":
                apply_counterop(regs, child.sc)
            elif child.kind == "item":
                regs["enumi"] = regs.get("enumi", 0) + 1
                child.num = regs["enumi"]
                child.top = top
                walk(child.children, inside_item=True)
            elif child.kind == "env":
                walk(child.children, inside_item=False)

    def walk(children, inside_item):
        for child in children:
            if child.kind == "env" and child.name == "enumerate":
                if inside_item:
                    process_enumerate(child.children, {"enumi": 0}, top=False)
                else:
                    process_enumerate(child.children, registers, top=True)
            elif child.kind == "env":
                walk(child.children, inside_item)
            elif child.kind == "item":
                walk(child.children, True)

    walk(root.children, False)
    return registers
