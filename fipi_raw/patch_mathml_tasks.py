#!/usr/bin/env python3
"""Патчер: подставляет правильные LaTeX-формулы в md_block для 17 ядерных задач.

Логика:
  1) Берём text_html задачи из all_tasks.json.
  2) Конвертируем через mathml_latex.convert_to_text → читабельный текст с $...$.
  3) В соответствующем _solved.json находим запись по short_id.
  4) Заменяем тело условия (между "### Задача ..." и "<details>") на новый текст.
  5) Сохраняем JSON.

Запуск: python fipi_raw/patch_mathml_tasks.py
"""

import json
import re
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mathml_latex import convert_to_text  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BATCHES = HERE / "batches"

SIDS = [
    "02ED46", "0A2956", "1AAFD9", "21CE59", "36C69F", "43845E", "4B1867",
    "659E38", "690DBD", "70FBAD", "7C983B", "C5E667", "D1746D", "D83B8D",
    "E15DC4", "E3563E", "F7A41C",
]


def load_all_tasks():
    with (HERE / "all_tasks.json").open() as f:
        return json.load(f)


def find_solved_batches():
    """Возвращает {short_id: (path, list_of_items)}."""
    mapping = {}
    for p in sorted(BATCHES.glob("batch_*_solved.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"  WARN: cannot load {p.name}: {e}")
            continue
        for idx, item in enumerate(data):
            sid = item.get("short_id")
            if sid in SIDS:
                mapping.setdefault(sid, []).append((p, idx))
    return mapping


def replace_condition_text(md_block: str, new_condition: str) -> str:
    """Заменяет тело условия (между заголовком "### Задача ..." и "<details>") на new_condition."""
    # Pattern: keep heading line; replace everything up to (but not including) <details>
    m = re.search(r"^(### Задача [^\n]*\n)(.*?)(\n<details>)", md_block, re.DOTALL | re.MULTILINE)
    if not m:
        # Fallback: пытаемся вставить после заголовка
        m2 = re.search(r"^(### Задача [^\n]*\n)", md_block, re.MULTILINE)
        if not m2:
            return md_block  # нет заголовка, не трогаем
        head = m2.group(1)
        rest = md_block[m2.end():]
        # Берём всё до <details> (если есть)
        if "<details>" in rest:
            tail_start = rest.index("<details>")
            tail = rest[tail_start:]
            return f"{head}\n{new_condition}\n\n{tail}"
        return f"{head}\n{new_condition}\n\n{rest}"
    head = m.group(1)
    closing = m.group(3)
    return f"{head}\n{new_condition}\n{closing}"


def main():
    print("Загружаем all_tasks.json ...")
    tasks = load_all_tasks()
    by_sid = {t["short_id"]: t for t in tasks if t["short_id"] in SIDS}
    print(f"Найдено в all_tasks: {len(by_sid)}/{len(SIDS)}")

    print("Сканируем solved-батчи ...")
    mapping = find_solved_batches()
    print(f"Найдено в solved-батчах: {len(mapping)}/{len(SIDS)}")

    changed_files = {}
    for sid in SIDS:
        if sid not in by_sid:
            print(f"  {sid}: NOT FOUND in all_tasks.json")
            continue
        if sid not in mapping:
            print(f"  {sid}: NOT FOUND in any solved batch")
            continue
        new_text = convert_to_text(by_sid[sid]["text_html"])
        # Удаляем «висящие» пробелы и двойные пробелы
        new_text = re.sub(r"[ \t]+", " ", new_text).strip()
        for (path, idx) in mapping[sid]:
            data = changed_files.setdefault(path, None)
            if data is None:
                data = json.loads(path.read_text(encoding="utf-8"))
                changed_files[path] = data
            item = data[idx]
            old_md = item.get("md_block", "")
            new_md = replace_condition_text(old_md, new_text)
            if new_md != old_md:
                item["md_block"] = new_md
                print(f"  {sid} ({path.name} [{idx}]): patched")
            else:
                print(f"  {sid} ({path.name} [{idx}]): unchanged (already correct)")

    for path, data in changed_files.items():
        if data is None:
            continue
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Сохранён: {path.name}")


if __name__ == "__main__":
    main()
