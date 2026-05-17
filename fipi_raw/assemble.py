#!/usr/bin/env python3
"""Финальная сборка корпуса задач.

Читает все batch_*_solved.json, группирует по video_topic_number,
копирует картинки, формирует topics/NN/tasks.md и README.md.

Запуск: python assemble.py
"""

import json
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOPICS = ROOT / "topics"
ANALYSIS = TOPICS / "_analysis"
BATCHES = HERE / "batches"

# MathML-конвертер (если был в md_block оставлен raw MathML или [FORMULA] плейсхолдер,
# попытаемся починить автоматически с помощью таблицы short_id → text_html).
sys.path.insert(0, str(HERE))
try:
    from mathml_latex import convert_to_text as _mml_convert  # type: ignore
except Exception:  # pragma: no cover
    _mml_convert = None  # type: ignore

_ALL_TASKS_CACHE = None


def _all_tasks_by_sid():
    global _ALL_TASKS_CACHE
    if _ALL_TASKS_CACHE is not None:
        return _ALL_TASKS_CACHE
    p = HERE / "all_tasks.json"
    if not p.exists():
        _ALL_TASKS_CACHE = {}
        return _ALL_TASKS_CACHE
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        _ALL_TASKS_CACHE = {}
        return _ALL_TASKS_CACHE
    _ALL_TASKS_CACHE = {t.get("short_id"): t for t in data if t.get("short_id")}
    return _ALL_TASKS_CACHE


def fix_mathml_in_md(item: dict) -> None:
    """Если md_block содержит raw MathML или плейсхолдеры [FORMULA] — пробуем заменить
    условие на конвертированный текст из text_html (через mathml_latex)."""
    if _mml_convert is None:
        return
    md = item.get("md_block", "")
    if not md:
        return
    needs_fix = ("[FORMULA]" in md) or ("<m:math" in md.lower())
    if not needs_fix:
        return
    sid = item.get("short_id")
    src = _all_tasks_by_sid().get(sid)
    if not src or not src.get("text_html"):
        return
    new_text = _mml_convert(src["text_html"]).strip()
    if not new_text:
        return
    # Заменяем тело условия между заголовком и <details>
    m = re.search(r"^(### Задача [^\n]*\n)(.*?)(\n<details>)", md, re.DOTALL | re.MULTILINE)
    if not m:
        return
    head = m.group(1)
    closing = m.group(3)
    item["md_block"] = f"{head}\n{new_text}\n{closing}" + md[m.end():]

VIDEO_DIRS = {
    1: "01_mathintro_kinematics",
    2: "02_kinematics_dynamics_statics",
    3: "03_conservation_oscillations",
    4: "04_thermodynamics",
    5: "05_electricity",
    6: "06_magnetism_induction",
    7: "07_optics_nuclear",
}

VIDEO_URLS = {
    1: "https://www.youtube.com/watch?v=w7QRXUW0-_4",
    2: "https://www.youtube.com/watch?v=vmAkV5AcjjA",
    3: "https://www.youtube.com/watch?v=WnamQVINasI",
    4: "https://www.youtube.com/watch?v=zARCSsmhkAo",
    5: "https://www.youtube.com/watch?v=lifDwWym4q0",
    6: "https://www.youtube.com/watch?v=o2xZOf1WvV8",
    7: "https://www.youtube.com/watch?v=LdzKcJ3o6CE",
    8: "https://www.youtube.com/watch?v=tyOdtGtD_Ss",
}

DIFFICULTY_ORDER = {"easy": 0, "medium": 1, "hard": 2, "сложный": 2, "средний": 1, "лёгкий": 0}


def load_solved_batches():
    """Загружает все batch_*_solved.json."""
    solved = []
    for p in sorted(BATCHES.glob("batch_*_solved.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            print(f"  {p.name}: {len(data)} задач")
            for item in data:
                item["_source_batch"] = p.name
                solved.append(item)
        except Exception as e:
            print(f"  {p.name}: ERROR {e}")
    return solved


def difficulty_key(diff):
    if not diff:
        return 1
    d = diff.lower().strip()
    return DIFFICULTY_ORDER.get(d, 1)


def copy_images_for_task(item, topic_dir):
    """Копирует картинки задачи в topic_dir/images/ и возвращает map url->local."""
    images_dir = topic_dir / "images"
    images_dir.mkdir(exist_ok=True)
    md = item.get("md_block", "")
    # Находим пути в md_block (формат ../../fipi_raw/images/GUID/file)
    img_paths = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", md)
    replacements = {}
    for path in img_paths:
        # Нормализуем — может быть ../../fipi_raw/... или fipi_raw/...
        normalized = path.lstrip("./").lstrip("/")
        if normalized.startswith("fipi_raw/"):
            src = ROOT / normalized
        elif "fipi_raw/" in normalized:
            # ../../fipi_raw/...
            idx = normalized.index("fipi_raw/")
            src = ROOT / normalized[idx:]
        else:
            src = ROOT / "fipi_raw" / normalized
        if not src.exists():
            continue
        # Копируем в topic_dir/images/<filename>
        dst = images_dir / src.name
        if not dst.exists():
            shutil.copy2(src, dst)
        # В md заменяем путь на images/<filename>
        replacements[path] = f"images/{src.name}"
    new_md = md
    for old, new in replacements.items():
        new_md = new_md.replace(f"({old})", f"({new})")
    item["md_block"] = new_md


def renumber_md(md_block, n):
    """Заменяет 'Задача ?' / 'Задача NN' на 'Задача N' в заголовке."""
    return re.sub(
        r"^### Задача [^\(]*",
        f"### Задача {n} ",
        md_block,
        count=1,
        flags=re.MULTILINE,
    )


def build_video_index():
    """Сводка по каждому видео."""
    out = {}
    for i in range(1, 9):
        p = ANALYSIS / f"video_{i:02d}.json"
        if p.exists():
            out[i] = json.loads(p.read_text(encoding="utf-8"))
    return out


def build_readme(video_num, video_info, items_count_by_diff, subtopics_present):
    title = video_info.get("main_topic", "")
    duration = video_info.get("duration_approx", "")
    section_name = video_info.get("main_section_name", "")
    formulas = video_info.get("key_formulas", [])
    concepts = video_info.get("key_concepts", [])
    subtopics = video_info.get("subtopics", [])

    lines = [
        f"# {video_num:02d} — {title}",
        "",
        f"**Раздел КЭС:** {section_name}",
        f"**Длительность видео:** {duration}",
        f"**Видео:** {VIDEO_URLS.get(video_num, '')}",
        "",
        "## Подтемы (из видео)",
        "",
    ]
    for s in subtopics:
        st = s.get("title", "")
        codes = ", ".join(s.get("kes_codes_guess", []) or s.get("kes_codes", []))
        time = s.get("approx_time", "")
        lines.append(f"- **{st}** _(КЭС: {codes}, время: {time})_")

    if formulas:
        lines += ["", "## Ключевые формулы", ""]
        for f in formulas:
            if isinstance(f, dict):
                lines.append(f"- `{f.get('formula', '')}` — {f.get('name', '')}")
            else:
                lines.append(f"- `{f}`")

    if concepts:
        lines += ["", "## Ключевые понятия", ""]
        for c in concepts[:20]:
            if isinstance(c, dict):
                lines.append(f"- **{c.get('name', '')}** — {c.get('description', '')}")
            else:
                lines.append(f"- {c}")

    lines += [
        "",
        "## Корпус задач",
        "",
        f"- Лёгкие: {items_count_by_diff.get(0, 0)}",
        f"- Средние: {items_count_by_diff.get(1, 0)}",
        f"- Сложные (включая 2-ю часть ОГЭ): {items_count_by_diff.get(2, 0)}",
        f"- **Всего:** {sum(items_count_by_diff.values())}",
        "",
        f"Подтемы, которые встретились в задачах: {', '.join(sorted(subtopics_present)) or '—'}",
        "",
        "См. файл [`tasks.md`](tasks.md).",
        "",
    ]
    return "\n".join(lines)


def build_tasks_md(video_num, video_info, items):
    title = video_info.get("main_topic", "")
    section_name = video_info.get("main_section_name", "")
    duration = video_info.get("duration_approx", "")

    # Группировка по подтемам
    by_diff = sorted(items, key=lambda x: (difficulty_key(x.get("difficulty")), x.get("subtopic_kes", "")))

    lines = [
        f"# {title}",
        "",
        f"> Раздел: {section_name}. Длительность видео: {duration}.",
        f"> Видео: {VIDEO_URLS.get(video_num, '')}",
        f"> Источник задач: банк ОГЭ ФИПИ (1-я и 2-я часть). Всего задач в файле: {len(by_diff)}.",
        "",
        "---",
        "",
    ]

    # Раздел по уровням
    sections = {
        0: ("ЛЁГКИЕ ЗАДАЧИ", "Определения, теория, расчёт в 1 действие."),
        1: ("СРЕДНИЕ ЗАДАЧИ", "Типовые задачи 1-й части ОГЭ, 2–3 действия."),
        2: ("СЛОЖНЫЕ ЗАДАЧИ", "Сложные задачи 1-й части и задачи 2-й части ОГЭ (развёрнутый ответ)."),
    }

    by_level = defaultdict(list)
    for item in by_diff:
        by_level[difficulty_key(item.get("difficulty"))].append(item)

    counter = 0
    for level, (head, sub) in sections.items():
        group = by_level.get(level, [])
        if not group:
            continue
        lines += [f"## {head} ({len(group)})", "", f"> {sub}", "", "---", ""]
        for it in group:
            counter += 1
            lines.append(renumber_md(it["md_block"], counter))
            lines.append("")
            lines.append("---")
            lines.append("")

    return "\n".join(lines)


def main():
    print("Загружаю решённые батчи ...")
    solved = load_solved_batches()
    if not solved:
        print("Нет solved-батчей.")
        return
    print(f"Всего решённых задач: {len(solved)}")

    # Группировка по video_topic_number
    by_video = defaultdict(list)
    for item in solved:
        n = item.get("video_topic_number")
        if not isinstance(n, int) or n < 1 or n > 8:
            print(f"  WARN: невалидный video_topic_number в {item.get('short_id')}: {n}")
            continue
        by_video[n].append(item)

    print()
    print(f"Распределение по видео: {dict(sorted({k: len(v) for k, v in by_video.items()}.items()))}")
    print()

    video_index = build_video_index()
    for n, dir_name in VIDEO_DIRS.items():
        topic_dir = TOPICS / dir_name
        topic_dir.mkdir(exist_ok=True)
        items = by_video.get(n, [])
        if not items:
            continue
        print(f"--- {dir_name}: {len(items)} задач ---")

        # Чиним остатки MathML / [FORMULA] плейсхолдеров перед сборкой
        for item in items:
            fix_mathml_in_md(item)

        # Копируем картинки
        for item in items:
            copy_images_for_task(item, topic_dir)

        # Считаем подтемы и сложности
        diff_counts = defaultdict(int)
        subs = set()
        for it in items:
            diff_counts[difficulty_key(it.get("difficulty"))] += 1
            sub = it.get("subtopic_kes")
            if sub:
                subs.add(sub)

        # Записываем tasks.md
        tasks_md = build_tasks_md(n, video_index.get(n, {}), items)
        (topic_dir / "tasks.md").write_text(tasks_md, encoding="utf-8")

        # Записываем README.md
        readme_md = build_readme(n, video_index.get(n, {}), diff_counts, subs)
        (topic_dir / "README.md").write_text(readme_md, encoding="utf-8")

        # Картинки count
        img_count = len(list((topic_dir / "images").glob("*"))) if (topic_dir / "images").exists() else 0
        print(f"  → tasks.md ({(topic_dir/'tasks.md').stat().st_size//1024} KB), images: {img_count}")

    print()
    print("Готово.")


if __name__ == "__main__":
    main()
