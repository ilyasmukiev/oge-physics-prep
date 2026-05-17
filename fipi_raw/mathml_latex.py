#!/usr/bin/env python3
"""MathML → LaTeX конвертер для ядерных формул ФИПИ.

Покрывает фрагменты вида:
  <m:mmultiscripts><base/><m:mprescripts/><Z/><A/></m:mmultiscripts>  → ^{A}_{Z}\\text{base}
  <m:msubsup><base/><sub/><sup/></m:msubsup>                          → ^{sup}_{sub}\\text{base}
  <m:msub>, <m:msup>                                                  → ^{}_{}
  <m:mfrac>                                                           → \\frac{}{}
  <m:msqrt>                                                           → \\sqrt{}
  <m:mover>op</m:mover>                                               → \\to / op
  <m:mtext>, <m:mn>, <m:mi>                                           → текст/число/идентификатор
  <m:mo>                                                              → оператор (+, →, ?)

После обработки text_html также захватываются хвостовые буквы (e.g. "<m:mtext>T</m:mtext>" затем
"<m:mtext>i</m:mtext>" вне mmultiscripts) — но в наших задачах либо база уже полная (Pu, He),
либо она дописана как соседний <span lang="EN-US">Au</span>.

Чтобы не возиться с разрывом базы между MathML и соседним span, мы:
  1) До конвертации захватываем «голую» mmultiscripts (без base) и присоединяем следующий
     текстовый фрагмент с латинской буквой как base.
  2) Конвертируем оставшийся MathML фрагмент в LaTeX inline-формулу $...$.
"""

import re
from html import unescape

# Все нужные MathML tag-имена
TAG_RE = re.compile(r"<m:([a-zA-Z]+)\b([^>]*)>(.*?)</m:\1>|<m:([a-zA-Z]+)\b([^>]*)/>", re.DOTALL)
SPAN_LANG_RE = re.compile(r'<span[^>]*lang="EN-US"[^>]*>([^<]+)</span>', re.IGNORECASE)
SPAN_GENERIC_RE = re.compile(r'<span[^>]*>([^<]+)</span>', re.IGNORECASE)
MML_RE = re.compile(r"<m:math\b[^>]*>(.*?)</m:math>", re.DOTALL)
WHITESPACE_RE = re.compile(r"\s+")


def strip_tags(s: str) -> str:
    """Удаляет любые HTML-теги, возвращая чистый текст."""
    return re.sub(r"<[^>]+>", "", s).strip()


def parse_node(s: str):
    """Разбивает строку на список узлов (имя, attrs, content) | str."""
    nodes = []
    pos = 0
    # Pattern: matches opening tag (possibly self-closing) with proper nesting
    open_pat = re.compile(r"<m:([a-zA-Z]+)\b([^>]*?)(/?)>")
    while pos < len(s):
        m = open_pat.search(s, pos)
        if not m:
            tail = s[pos:].strip()
            if tail:
                nodes.append(tail)
            break
        if m.start() > pos:
            txt = s[pos:m.start()].strip()
            if txt:
                nodes.append(txt)
        tag = m.group(1)
        attrs = m.group(2) or ""
        self_close = m.group(3) == "/"
        if self_close:
            nodes.append((tag, attrs, ""))
            pos = m.end()
            continue
        # find matching closer (account for nested same-tag)
        close_pat = re.compile(rf"<m:{tag}\b[^>]*>|</m:{tag}>")
        depth = 1
        scan = m.end()
        while depth > 0:
            cm = close_pat.search(s, scan)
            if not cm:
                # Malformed; treat rest as content
                content = s[m.end():]
                nodes.append((tag, attrs, content))
                pos = len(s)
                break
            tok = cm.group(0)
            if tok.startswith("</"):
                depth -= 1
                if depth == 0:
                    content = s[m.end():cm.start()]
                    nodes.append((tag, attrs, content))
                    pos = cm.end()
                    break
                scan = cm.end()
            else:
                # opening of same tag → increase depth
                depth += 1
                scan = cm.end()
        else:
            pos = len(s)
    return nodes


def render_nodes(nodes) -> str:
    out = []
    for n in nodes:
        if isinstance(n, str):
            out.append(n.strip())
            continue
        tag, attrs, content = n
        out.append(render_node(tag, attrs, content))
    return "".join(out)


def text_of(content: str) -> str:
    """Возвращает плоский текст из MathML-фрагмента (для индексов/баз)."""
    # упрощённо: пробежаться по всем <m:mn>, <m:mi>, <m:mtext>
    nodes = parse_node(content)
    parts = []
    for n in nodes:
        if isinstance(n, str):
            t = strip_tags(n).strip()
            if t:
                parts.append(t)
            continue
        tag, _, c = n
        if tag in ("mn", "mi", "mtext"):
            parts.append(strip_tags(c).strip())
        elif tag in ("mrow", "mstyle", "semantics"):
            parts.append(text_of(c))
        else:
            parts.append(render_node(tag, _, c))
    return "".join(p for p in parts if p)


def render_node(tag: str, attrs: str, content: str) -> str:
    """Преобразует один MathML-узел в LaTeX."""
    if tag in ("math", "mstyle", "mrow", "semantics"):
        return render_nodes(parse_node(content))
    if tag == "mtext":
        t = strip_tags(content)
        if t in ("", " "):
            return ""
        # Простые латинские/русские буквы оставляем как \text{}
        if re.fullmatch(r"[A-Za-zА-Яа-я.,]+", t):
            return rf"\text{{{t}}}"
        return t
    if tag == "mi":
        t = strip_tags(content).strip()
        if not t:
            return ""
        # Одиночная переменная
        return t
    if tag == "mn":
        t = strip_tags(content).strip()
        return t
    if tag == "mo":
        t = strip_tags(content).strip()
        # Спец-замены
        repl = {
            "→": r" \to ",
            "⟶": r" \to ",
            "®": r" \to ",  # часто встречается как искажение
            "¾": "",        # cp-1251 artifact возле "→" — пропускаем
            "−": "-",
            "·": r" \cdot ",
            ".": ".",
            "?": "?",
            "+": " + ",
            "=": " = ",
        }
        return repl.get(t, t)
    if tag == "mprescripts":
        return ""  # маркер; обрабатывается mmultiscripts
    if tag == "msub":
        nodes = parse_node(content)
        if len(nodes) >= 2:
            base = render_node_or_str(nodes[0])
            sub = render_node_or_str(nodes[1])
            return f"{base}_{{{sub}}}"
        return render_nodes(nodes)
    if tag == "msup":
        nodes = parse_node(content)
        if len(nodes) >= 2:
            base = render_node_or_str(nodes[0])
            sup = render_node_or_str(nodes[1])
            return f"{base}^{{{sup}}}"
        return render_nodes(nodes)
    if tag == "msubsup":
        nodes = parse_node(content)
        if len(nodes) >= 3:
            base = render_node_or_str(nodes[0])
            sub = render_node_or_str(nodes[1])
            sup = render_node_or_str(nodes[2])
            return f"{{}}^{{{sup}}}_{{{sub}}}{base}"
        return render_nodes(nodes)
    if tag == "mmultiscripts":
        # Обрабатываем: [base ... <m:mprescripts/> sub sup ...]
        nodes = parse_node(content)
        # Базу собираем до mprescripts; пре-скрипты — после.
        base_nodes = []
        pre_nodes = []
        seen_pre = False
        for n in nodes:
            if isinstance(n, tuple) and n[0] == "mprescripts":
                seen_pre = True
                continue
            if not seen_pre:
                base_nodes.append(n)
            else:
                pre_nodes.append(n)
        base = render_nodes(base_nodes).strip()
        # base может быть пустым (например, элемент дописан соседним span как Au)
        if not base:
            base = ""
        # Pre-scripts: пары (sub, sup)
        sub = ""
        sup = ""
        if len(pre_nodes) >= 2:
            sub = render_node_or_str(pre_nodes[0])
            sup = render_node_or_str(pre_nodes[1])
        elif len(pre_nodes) == 1:
            sub = render_node_or_str(pre_nodes[0])
        # Чистим символы
        sub = sub.strip()
        sup = sup.strip()
        if base:
            return f"{{}}^{{{sup}}}_{{{sub}}}{base}"
        else:
            # Без базы — позиция для следующего символа (передаётся в text_html как соседний span)
            return f"{{}}^{{{sup}}}_{{{sub}}}"
    if tag == "mover":
        nodes = parse_node(content)
        if len(nodes) >= 1:
            base = render_node_or_str(nodes[0])
            return base
        return ""
    if tag == "munder":
        nodes = parse_node(content)
        if len(nodes) >= 1:
            return render_node_or_str(nodes[0])
        return ""
    if tag == "mfrac":
        nodes = parse_node(content)
        if len(nodes) >= 2:
            num = render_node_or_str(nodes[0])
            den = render_node_or_str(nodes[1])
            return rf"\frac{{{num}}}{{{den}}}"
        return render_nodes(nodes)
    if tag == "msqrt":
        inner = render_nodes(parse_node(content))
        return rf"\sqrt{{{inner}}}"
    if tag in ("mspace",):
        return " "
    # Fallback: рекурсивно
    return render_nodes(parse_node(content))


def render_node_or_str(n):
    if isinstance(n, str):
        return strip_tags(n).strip()
    tag, attrs, content = n
    return render_node(tag, attrs, content)


def mathml_to_latex(mml: str) -> str:
    """Преобразует строку с MathML в LaTeX-строку (без `$`)."""
    mml = unescape(mml)
    return render_nodes(parse_node(mml))


def convert_text_html(text_html: str) -> str:
    """Берёт text_html, ищет все <m:math>…</m:math> и заменяет на `$…$`.

    Дополнительно: если за MathML с пустой базой следует <span lang="EN-US">...</span>
    с одиночной/двойной латинской буквой — то приклеиваем её внутрь $...$ как \\text{base}.
    Также обрабатывает редкий случай, когда после mmultiscripts с базой "T" идёт <m:mtext>i</m:mtext>
    или соседний <m:mtext>s</m:mtext> — в render_node это уже учитывается через text_of.
    """
    s = text_html

    # Сначала уберём обёртку <span class="mml">...</span> — она мешает приклеивать соседние spans.
    s = re.sub(r'<span\s+class="mml">\s*(<m:math\b.*?</m:math>)\s*</span>', r"\1", s, flags=re.DOTALL)

    # Шаг 1: найти все <m:math>...</m:math> и их позиции
    def repl_math(match):
        mml = match.group(0)
        try:
            latex = mathml_to_latex(mml)
        except Exception:
            latex = ""
        latex = latex.strip()
        if not latex:
            return ""
        return f"<<<MATH:{latex}>>>"

    s = MML_RE.sub(repl_math, s)

    # Шаг 2: для каждой математической метки ищем следующий «голый» <span> с латиницей и подклеиваем его в формулу
    # Pattern: <<<MATH:^{...}_{...}>>> сразу за которой <span lang="EN-US">XXX</span>
    def attach_element(match):
        latex = match.group(1)
        elem = match.group(2).strip()
        # элемент = буквы (короткие, до 3х)
        if re.fullmatch(r"[A-Za-z]{1,3}", elem):
            # Если latex заканчивается на ${...}^...$ без \text{...} — приклеиваем
            if r"\text{" not in latex.split("}")[-1] and not latex.rstrip().endswith("}\\text{}"):
                # Если последний токен — позиционирующее ^{}_{} без базы
                if re.search(r"\}_\{\d*\}\s*$", latex):
                    return f"<<<MATH:{latex}\\text{{{elem}}}>>>"
                # Просто конкатенируем
                return f"<<<MATH:{latex}\\text{{{elem}}}>>>"
        return match.group(0)

    # Применяем повторно для пары math+span
    prev = None
    while prev != s:
        prev = s
        s = re.sub(
            r"<<<MATH:([^>]+?)>>>\s*<span[^>]*lang=\"EN-US\"[^>]*>([^<]+)</span>",
            attach_element,
            s,
        )
        # И вариант без lang, но с <span>...</span> с латиницей
        s = re.sub(
            r"<<<MATH:([^>]+?)>>>\s*<span[^>]*>([A-Za-z]{1,3})</span>",
            attach_element,
            s,
        )

    # Шаг 2b: после math-марки с базой типа \text{T}, если ИДЁТ сразу <m:math> с
    # одним <m:mtext>i</m:mtext> или соседний <span>i</span>, или вообще близкий
    # одиночный латинский символ — пристыковываем тоже.
    # (для случаев "Ti", "Os", "Rf" где буква разорвана между MathML/span)
    # Это уже обрабатывается на уровне рендеринга mtext + mmultiscripts, поэтому в LaTeX
    # может получиться \text{T}\text{i}. Сольём такие пары:
    def coalesce_text(match):
        a = match.group(1)
        b = match.group(2)
        return rf"\text{{{a}{b}}}"

    # Шаг 3: окончательное преобразование меток в `$...$`
    def finalize(match):
        latex = match.group(1).strip()
        # Сольём цепочки \text{X}\text{Y}\text{Z} → \text{XYZ}
        prev = None
        cur = latex
        while prev != cur:
            prev = cur
            cur = re.sub(r"\\text\{([^{}]+)\}\\text\{([^{}]+)\}", coalesce_text, cur)
        latex = cur
        # Убрать дубль пробелов, чистить хвостовой пунктуатор внутри
        latex = re.sub(r"\s+", " ", latex).strip()
        # Знак вопроса / точка не должны быть внутри формулы — вынесем
        trailing = ""
        m = re.search(r"([?.,;!]+)$", latex)
        if m:
            trailing = m.group(1).replace(r"\text{.}", ".").replace(r"\text{,}", ",")
            latex = latex[: m.start()].rstrip()
        # Также \text{.} / \text{,} в конце вынести
        m2 = re.search(r"\\text\{([.,;!?])\}\s*$", latex)
        if m2:
            trailing = m2.group(1) + trailing
            latex = latex[: m2.start()].rstrip()
        if not latex:
            return trailing
        return f"${latex}${trailing}"
    s = re.sub(r"<<<MATH:([^>]+?)>>>", finalize, s)

    # Исправить мохибэйк ¾® → → (cp1251 артефакт стрелки)
    s = s.replace("¾®", "→").replace("¾ ®", "→").replace("¾", "").replace("®", "→")

    # Сольём типичный артефакт "$...$*n*" → "$...n$" — символ n был отдельным <i>
    s = re.sub(r"(\$[^$]*\$)\s*\*([A-Za-zα-ωΑ-Ω])\*", lambda m: m.group(1)[:-1] + m.group(2) + "$", s)
    # Также вариант "$...$<i>n</i>" с прямым HTML-тегом
    s = re.sub(r"(\$[^$]*\$)\s*<i[^>]*>([A-Za-z])</i>", lambda m: m.group(1)[:-1] + m.group(2) + "$", s)
    s = re.sub(r"(\$[^$]*\$)\s*<i[^>]*><span[^>]*>([A-Za-z])</span></i>", lambda m: m.group(1)[:-1] + m.group(2) + "$", s)

    # Убрать ведущие {}^{}_{} без баз... мы их оставляем явно как ${}^{...}_{...}$.
    # KaTeX рендерит это корректно.

    return s


def html_to_markdown_text(html: str) -> str:
    """Минимально превращает HTML абзаца в markdown текст: убирает теги, оставляя
    содержание $...$ и нормальные слова. Заменяет <br>, <p> на разрывы строк."""
    # сохранить инлайн математику
    h = html
    # удалить <td>, и обёртки cell_0
    h = re.sub(r"<br\s*/?>", " ", h, flags=re.IGNORECASE)
    h = re.sub(r"</?p[^>]*>", "\n\n", h, flags=re.IGNORECASE)
    h = re.sub(r"</?td[^>]*>", "", h, flags=re.IGNORECASE)
    h = re.sub(r"</?span[^>]*>", "", h, flags=re.IGNORECASE)
    h = re.sub(r"</?i\b[^>]*>", "*", h, flags=re.IGNORECASE)
    h = re.sub(r"</?b\b[^>]*>", "**", h, flags=re.IGNORECASE)
    h = re.sub(r"<[^>]+>", " ", h)  # остальные теги
    h = unescape(h)
    h = re.sub(r"[ \t]+", " ", h)
    h = re.sub(r"\n\s*\n", "\n\n", h)
    return h.strip()


def convert_to_text(text_html: str) -> str:
    """Полный пайплайн: text_html → markdown-текст с LaTeX inline-формулами `$...$`."""
    converted = convert_text_html(text_html)
    return html_to_markdown_text(converted)


# === Тесты ===
if __name__ == "__main__":
    import json
    import sys

    samples = {
        "02ED46": (
            '<m:math><m:mstyle displaystyle="true"><m:mrow><m:mmultiscripts>'
            '<m:mrow></m:mrow><m:mprescripts></m:mprescripts><m:mrow><m:mn>79</m:mn></m:mrow>'
            '<m:mrow><m:mn>179</m:mn></m:mrow></m:mmultiscripts></m:mrow></m:mstyle></m:math>',
            r"^{179}_{79}",
        ),
        "1AAFD9": (
            '<m:math><m:mstyle displaystyle="true"><m:mrow><m:mmultiscripts>'
            '<m:mi>C</m:mi><m:mprescripts></m:mprescripts><m:mn>6</m:mn><m:mrow><m:mn>14</m:mn></m:mrow>'
            '</m:mmultiscripts></m:mrow></m:mstyle></m:math>',
            r"^{14}_{6}C",
        ),
    }
    for sid, (mml, expected) in samples.items():
        got = mathml_to_latex(mml).strip()
        ok = got == expected
        print(f"{sid}: {'OK' if ok else 'FAIL'}: got={got!r}, expected={expected!r}")

    # Real text_html → text
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            data = json.load(f)
        sids = ['02ED46', '0A2956', '1AAFD9', '21CE59', '36C69F', '4B1867', '70FBAD', 'C5E667', 'D1746D', 'E15DC4', 'E3563E', 'F7A41C']
        for t in data:
            if t['short_id'] in sids:
                print(f"\n=== {t['short_id']} ===")
                print(convert_to_text(t['text_html']))
