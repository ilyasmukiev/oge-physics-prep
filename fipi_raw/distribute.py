#!/usr/bin/env python3
"""Распределение FIPI задач между параллельными агентами.

Создаёт батчи в /Users/nnn/oge 16may/fipi_raw/batches/

- 1099 задач 1-й части (не Full) → 8 батчей × ~138 задач (batch_p1_NN.json)
- 407 задач 2-й части (Full)     → 8 батчей × ~51 задач (batch_p2_NN.json)
- Также сохраняется topic_map.json — сводная карта тем для агентов
"""

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

BATCHES_DIR = HERE / "batches"
BATCHES_DIR.mkdir(exist_ok=True)


def load_all_tasks():
    return json.loads((HERE / "all_tasks.json").read_text(encoding="utf-8"))


def load_video_topics():
    """Сводная карта 8 видео для агентов: тема + подтемы + KEC."""
    analysis_dir = ROOT / "topics" / "_analysis"
    videos = []
    for i in range(1, 9):
        p = analysis_dir / f"video_{i:02d}.json"
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        videos.append({
            "video_number": d.get("video_number", i),
            "main_topic": d.get("main_topic", ""),
            "main_section_kes": d.get("main_section_kes", ""),
            "main_section_name": d.get("main_section_name", ""),
            "duration_approx": d.get("duration_approx", ""),
            "subtopics": [
                {
                    "title": s.get("title", ""),
                    "kes_codes": s.get("kes_codes_guess", []),
                }
                for s in d.get("subtopics", [])
            ],
            "key_formulas": d.get("key_formulas", []),
        })
    return videos


def split_into_batches(items, n):
    random.seed(42)  # детерминированно для reproducibility
    shuffled = items[:]
    random.shuffle(shuffled)
    batches = [[] for _ in range(n)]
    for i, t in enumerate(shuffled):
        batches[i % n].append(t)
    return batches


def slim_task(t):
    """Уменьшаем размер задачи для батча — убираем лишнее html."""
    return {
        "short_id": t["short_id"],
        "guid": t["guid"],
        "answer_type": t["answer_type"],
        "section_ids": t["section_ids"],
        "section_names": t["section_names"],
        "kes_codes": t["kes_codes"],
        "kes_topics": t["kes_topics"],
        "text": t["text_plain"],
        "variants": t["variants"],
        "is_full_answer": t["is_full_answer"],
        "image_local_paths": [
            f"fipi_raw/images/{t['guid']}/{url.rsplit('/', 1)[-1]}"
            for url in t["image_urls"]
        ],
    }


def main():
    tasks = load_all_tasks()
    print(f"Всего задач: {len(tasks)}")

    part1 = [slim_task(t) for t in tasks if not t["is_full_answer"]]
    part2 = [slim_task(t) for t in tasks if t["is_full_answer"]]
    print(f"1-я часть: {len(part1)}, 2-я часть: {len(part2)}")

    # 1-я часть → 8 батчей
    batches_p1 = split_into_batches(part1, 8)
    for i, batch in enumerate(batches_p1, 1):
        path = BATCHES_DIR / f"batch_p1_{i:02d}.json"
        path.write_text(json.dumps(batch, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  batch_p1_{i:02d}: {len(batch)} задач → {path.stat().st_size // 1024} KB")

    # 2-я часть → 8 батчей
    batches_p2 = split_into_batches(part2, 8)
    for i, batch in enumerate(batches_p2, 1):
        path = BATCHES_DIR / f"batch_p2_{i:02d}.json"
        path.write_text(json.dumps(batch, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  batch_p2_{i:02d}: {len(batch)} задач → {path.stat().st_size // 1024} KB")

    # Карта тем — общая для всех агентов
    topic_map = load_video_topics()
    map_path = HERE / "topic_map.json"
    map_path.write_text(json.dumps(topic_map, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\ntopic_map.json: {map_path.stat().st_size // 1024} KB")

    print(f"\nГотово. Батчи в {BATCHES_DIR}")


if __name__ == "__main__":
    main()
