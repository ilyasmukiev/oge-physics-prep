#!/usr/bin/env python3
"""Brute-force ground truth: для wrong-задач SELECTN/SELECTONE/ACCORD/TXTPC
перебираем все возможные ответы через FIPI solve.php пока не получим '3' (верно).

Sаves /Users/nnn/oge 16may/fipi_raw/ground_truth.json
"""

import itertools
import json
import logging
import pathlib
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

PROJ = "B24AFED7DE6AB5BC461219556CCA4F9B"
BASE = "https://oge.fipi.ru"
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent

LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "harvest_ground_truth.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("harvest")


def make_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (study)",
        "Referer": f"{BASE}/bank/index.php?proj={PROJ}",
        "X-Requested-With": "XMLHttpRequest",
    })
    s.verify = False
    s.get(f"{BASE}/bank/index.php?proj={PROJ}", timeout=30)
    return s


_local = threading.local()


def get_session():
    if not hasattr(_local, "s"):
        _local.s = make_session()
    return _local.s


def post_check(guid: str, answer: str) -> str:
    s = get_session()
    try:
        r = s.post(
            f"{BASE}/bank/solve.php",
            data={"guid": guid, "answer": answer, "ajax": "1", "proj": PROJ},
            timeout=10,
        )
        return r.text.strip()
    except Exception as exc:
        log.warning(f"  HTTP fail for {guid} answer={answer}: {exc}")
        return "ERR"


def detect_n_options(variants):
    """Сколько вариантов ответа у задачи (3-8)."""
    if not variants:
        return 5  # дефолт
    n = len(variants)
    if n < 2:
        return 5
    if n > 8:
        return 8
    return n


def gen_selectone(n_opts: int):
    """4 (или N) вариантов выбора одного — отвечать цифрой."""
    return [str(i) for i in range(1, n_opts + 1)]


def gen_selectn(n_opts: int, min_chosen=2, max_chosen=None):
    """SELECTN: правильны 2 или 3 варианта обычно. Формат FIPI — БИТМАСК '10010'."""
    if max_chosen is None:
        max_chosen = min(n_opts - 1, 4)
    answers = []
    for k in range(min_chosen, max_chosen + 1):
        for combo in itertools.combinations(range(n_opts), k):
            mask = ["0"] * n_opts
            for i in combo:
                mask[i] = "1"
            answers.append("".join(mask))
    return answers


def gen_accord(n_letters: int, n_options: int):
    """Accord: А, Б, В... — каждому свой номер 1..N. Формат FIPI: последовательность цифр напр. '312'."""
    # Сначала без повторений (более вероятно)
    if n_letters <= n_options:
        for combo in itertools.permutations(range(1, n_options + 1), n_letters):
            yield "".join(str(x) for x in combo)
    # Затем с повторениями (если задача допускает)
    for combo in itertools.product(range(1, n_options + 1), repeat=n_letters):
        s = "".join(str(x) for x in combo)
        if n_letters <= n_options:
            # already tried no-repeat
            if len(set(combo)) == n_letters:
                continue
        yield s


def gen_txtpc(n_letters: int, n_words: int):
    """TxtPartChoice: А, Б, В, Г — каждому слово из списка 1..N. Обычно без повторений."""
    for combo in itertools.permutations(range(1, n_words + 1), min(n_letters, n_words)):
        yield "".join(str(x) for x in combo)


def detect_accord_dims(text_plain: str, variants):
    """Определить сколько строк (А/Б/В) и сколько колонок (1/2/3...) в задаче Accord/TxtPC."""
    # Считаем буквы и цифры с круглой скобкой
    import re
    letters = set(re.findall(r"\b([АБВГДЕ])\)", text_plain))
    digits = set(re.findall(r"\b([1-9])\)", text_plain))
    n_let = len(letters) if letters else 2
    n_dig = len(digits) if digits else (len(variants) if variants else 4)
    return n_let, n_dig


def harvest_one(task):
    """Перебрать все ответы для одной задачи. Возвращает найденный правильный."""
    sid = task["short_id"]
    guid = task["guid"]
    atype = task["answer_type"]
    variants = task.get("variants", [])
    text = task.get("text_plain", "")

    if atype.startswith("Выбор ответа из"):
        # SelectOne — 4 варианта обычно
        candidates = gen_selectone(detect_n_options(variants))
    elif atype.startswith("Выбор ответов из"):
        # SelectN — битмаски
        n = detect_n_options(variants) or 5
        candidates = gen_selectn(n)
    elif atype.startswith("Установление"):
        # Accord
        n_let, n_dig = detect_accord_dims(text, variants)
        candidates = list(itertools.islice(gen_accord(n_let, n_dig), 200))
    elif atype.startswith("Расстановка"):
        # TxtPartChoice
        n_let, n_dig = detect_accord_dims(text, variants)
        candidates = list(itertools.islice(gen_txtpc(n_let, max(n_dig, n_let + 2)), 200))
    else:
        return {"short_id": sid, "guid": guid, "answer_type": atype, "correct": None, "tries": 0, "reason": "unsupported_type"}

    tries = 0
    for cand in candidates:
        tries += 1
        r = post_check(guid, cand)
        if r in ("3", "1"):
            return {"short_id": sid, "guid": guid, "answer_type": atype, "correct": cand, "tries": tries, "reason": "ok"}
        # тонкая пауза
        time.sleep(0.05)
    return {"short_id": sid, "guid": guid, "answer_type": atype, "correct": None, "tries": tries, "reason": "exhausted"}


def main():
    wrong = json.loads((HERE / "wrong_answers.json").read_text(encoding="utf-8"))
    all_tasks = {t["short_id"]: t for t in json.loads((HERE / "all_tasks.json").read_text(encoding="utf-8"))}
    log.info(f"Wrong total: {len(wrong)}")

    # Фильтруем только supported типы
    targets = []
    for w in wrong:
        sid = w["short_id"]
        orig = all_tasks.get(sid)
        if not orig:
            continue
        atype = orig.get("answer_type", "")
        if not any(atype.startswith(p) for p in ("Выбор ответа из", "Выбор ответов из", "Установление", "Расстановка")):
            continue
        targets.append({
            "short_id": sid,
            "guid": orig["guid"],
            "answer_type": atype,
            "variants": orig.get("variants", []),
            "text_plain": orig.get("text_plain", ""),
        })
    log.info(f"Будем брутфорсить: {len(targets)}")

    # Параллельно через ThreadPoolExecutor
    results = []
    done = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(harvest_one, t): t for t in targets}
        for fut in as_completed(futures):
            try:
                r = fut.result()
            except Exception as exc:
                t = futures[fut]
                r = {"short_id": t["short_id"], "guid": t["guid"], "answer_type": t["answer_type"], "correct": None, "tries": 0, "reason": f"ex:{exc}"}
            results.append(r)
            done += 1
            if done % 20 == 0:
                ok = sum(1 for x in results if x.get("correct"))
                log.info(f"  Progress: {done}/{len(targets)}, found correct: {ok}")

    # Save
    out = HERE / "ground_truth.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = sum(1 for r in results if r.get("correct"))
    log.info(f"Saved ground truth: {ok}/{len(results)} разгадано")
    by_type = {}
    for r in results:
        t = r["answer_type"]
        by_type.setdefault(t, {"ok": 0, "total": 0})
        by_type[t]["total"] += 1
        if r.get("correct"):
            by_type[t]["ok"] += 1
    for t, st in by_type.items():
        log.info(f"  {t}: {st['ok']}/{st['total']}")


if __name__ == "__main__":
    main()
