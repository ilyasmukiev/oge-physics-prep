#!/usr/bin/env python3
"""Проверка ответов из решённых задач через FIPI solve.php.

API: POST https://oge.fipi.ru/bank/solve.php
  body: guid=<32hex>, answer=<str>, ajax=1, proj=<PROJ>
  response (text/plain):
    '3' = ВЕРНО
    '2' = НЕВЕРНО
    '0' = пустой ответ / ошибка
    '1' = SOLVED (после первого правильного, тоже считаем как correct)

Цель: для всех 1096 задач 1-й части (SELECTONE/SELECTN/SHORT/ACCORD/TXTPC)
извлечь наш agent_answer из md_block ("**Ответ:** ..."), нормализовать под формат
FIPI, проверить, сохранить отчёты.

Outputs:
  fipi_raw/verification.json         — полный список с вердиктами
  fipi_raw/wrong_answers.json        — только неправильные (для пересмотра)
  fipi_raw/verification_summary.txt  — статистика
  fipi_raw/verification_map.json     — {short_id: verified|wrong|unchecked}
"""

import glob
import json
import logging
import pathlib
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

PROJ = "B24AFED7DE6AB5BC461219556CCA4F9B"
BASE = "https://oge.fipi.ru"
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent

LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOG_PATH = LOG_DIR / "verify_answers.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("verify")

# ---------------- Session warm-up ----------------

_session_lock = threading.Lock()


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (study, solution verification)",
        "Referer": f"{BASE}/bank/index.php?proj={PROJ}",
    })
    s.verify = False
    # Warm: GET index to receive PHPSESSID + session-cookie
    s.get(f"{BASE}/bank/index.php?proj={PROJ}", timeout=30)
    return s


# ---------------- Answer extraction from md_block ----------------

# **Ответ:** ... (на всю остальную строку до \n или конца блока)
ANSWER_RE = re.compile(r"\*\*Ответ:?\*\*\s*([^\n]+)", re.IGNORECASE)
# А)–1, Б)–2 / А-1 Б-2 / А → 1 / etc. Match Cyrillic letters А Б В Г Д Е with digits.
PAIR_RE = re.compile(
    r"([АБВГДЕабвгде])\s*[)\-–—:→  ]*\s*(\d)",
    re.UNICODE,
)
# **22** в конце — bold-обёрнутый итог
BOLD_TAIL_RE = re.compile(r"\*\*(\d{2,6})\*\*")
# Просто число (целое или с десятичной)
NUM_RE = re.compile(r"^[-+]?\d+(?:[.,]\d+)?$")
# Извлечь первое число из строки
FIRST_NUM_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
# Цифры подряд (для SELECTN/ACCORD/TXTPC, например "13", "234")
DIGITS_RE = re.compile(r"^\d{1,8}$")
# Подстрока из чередующихся букв-цифр для accord/txtpc
SEQ_DIGITS_RE = re.compile(r"\d")


def extract_answer_raw(md_block: str) -> Optional[str]:
    """Достать первое значение после **Ответ:** ..."""
    m = ANSWER_RE.search(md_block or "")
    if not m:
        return None
    return m.group(1).strip()


def normalize_short(raw: str) -> list[str]:
    """Краткий ответ: число (без единиц), оба разделителя (`.` и `,`).
    Handles unicode minus, decimal commas, units."""
    if raw is None:
        return []
    # Нормализуем минусы (Unicode → ASCII)
    s = raw.strip().replace("−", "-").replace("–", "-").replace("—", "-")
    # Bold-tail: "...→ **22**" — приоритет
    m_bold = BOLD_TAIL_RE.search(s)
    if m_bold:
        n = m_bold.group(1)
        return list({n, n.replace(",", "."), n.replace(".", ",")})
    # Голое число
    if NUM_RE.match(s):
        cands = {s.replace(",", "."), s.replace(".", ",")}
        return list(cands)
    # Первое число в строке (отбрасывает единицы измерения "25 Дж", "60 Кл")
    # Включаем знак, если есть впереди
    m_num = re.search(r"-?\d+(?:[.,]\d+)?", s)
    if m_num:
        n = m_num.group(0)
        # Не теряем знак: если в исходной строке цифре предшествовал минус — он уже в n
        cands = {n, n.replace(",", "."), n.replace(".", ",")}
        # Также пробуем без знака как fallback (на случай если по условию модулю)
        if n.startswith("-"):
            no_sign = n[1:]
            cands.add(no_sign)
            cands.add(no_sign.replace(",", "."))
            cands.add(no_sign.replace(".", ","))
        return list(cands)
    # Возможно просто слово (например "север") — отправим как есть
    return [s]


def normalize_selectone(raw: str) -> list[str]:
    """Выбор 1 из 4 — нужна цифра 1-4. Берём первую цифру."""
    s = raw.strip()
    m = re.search(r"[1-9]", s)
    if m:
        return [m.group(0)]
    return [s]


def normalize_selectn(raw: str) -> list[str]:
    """ВАЖНО: FIPI ожидает бинарный битмаск из 5 символов '0'/'1'.
    Пример: agent_answer='13' (выбраны 1-й и 3-й варианты) → '10100'.
    Все SELECTN-задачи в банке имеют ровно N=5 опций.
    Возвращаем несколько кандидатов: основной битмаск + альтернативные (с подмножествами цифр)."""
    s = raw.strip()
    # Bold-tail
    m_bold = BOLD_TAIL_RE.search(s)
    digits_pool = []
    if m_bold:
        digits_pool = list(m_bold.group(1))
    else:
        # Извлекаем все цифры 1-5 из строки (часто в скобках идёт пояснение, но первая группа — основная)
        m = re.search(r"\b(\d{1,6})\b", s)
        if m:
            digits_pool = list(m.group(1))
    # Уникальные цифры 1-5
    digits = sorted({d for d in digits_pool if d in "12345"})
    if not digits:
        return [s]
    # Главный кандидат: битмаск
    mask = ["0"] * 5
    for d in digits:
        mask[int(d) - 1] = "1"
    primary = "".join(mask)
    cands = [primary]
    # Fallback: формат как агент написал (просто цифры — пригодится если FIPI всё-таки примет)
    raw_digits = "".join(digits)
    if raw_digits and raw_digits != primary:
        cands.append(raw_digits)
    return cands


def normalize_accord(raw: str) -> list[str]:
    """Установление соответствия: 'А–1, Б–2, В–3' -> '123'.
    Если в md написано просто '123' / '1 2 3' — тоже нормализуем."""
    s = raw.strip()
    # 1) Извлечь пары буква-цифра
    pairs = PAIR_RE.findall(s)
    if pairs:
        # Сортируем по русскому алфавиту: А=0, Б=1, В=2, Г=3, Д=4, Е=5
        order = "АБВГДЕ"
        pairs_unique = {}
        for letter, digit in pairs:
            L = letter.upper()
            if L not in pairs_unique:
                pairs_unique[L] = digit
        # Сортировка по алфавиту
        sorted_pairs = sorted(pairs_unique.items(), key=lambda x: order.index(x[0]) if x[0] in order else 99)
        ans = "".join(d for _, d in sorted_pairs)
        return [ans, " ".join(d for _, d in sorted_pairs)]
    # 2) Bold-tail
    m_bold = BOLD_TAIL_RE.search(s)
    if m_bold:
        cand = m_bold.group(1)
        return [cand, " ".join(cand)]
    # 3) Чистая цепочка цифр
    digits = "".join(SEQ_DIGITS_RE.findall(s))
    if digits and 2 <= len(digits) <= 10:
        return [digits, " ".join(digits)]
    return [s]


def normalize_txtpc(raw: str) -> list[str]:
    """Расстановка терминов — аналогично ACCORD."""
    return normalize_accord(raw)


NORMALIZERS = {
    "Краткий ответ": normalize_short,
    "Выбор ответа из предложенных вариантов": normalize_selectone,
    "Выбор ответов из предложенных вариантов": normalize_selectn,
    "Установление соответствия": normalize_accord,
    "Расстановка терминов": normalize_txtpc,
}


# ---------------- FIPI request ----------------

def check_one(
    session: requests.Session,
    guid: str,
    candidates: list[str],
    *,
    pause: float = 0.0,
) -> tuple[bool, str, str]:
    """Шлём кандидатов по очереди до первого '3'. Возвращаем (ok, used_answer, last_response)."""
    last_resp = ""
    for ans in candidates:
        try:
            r = session.post(
                f"{BASE}/bank/solve.php",
                data={"guid": guid, "answer": ans, "ajax": "1", "proj": PROJ},
                headers={"X-Requested-With": "XMLHttpRequest"},
                timeout=20,
            )
            last_resp = r.text.strip()
            # '3' = верно, '1' = (после localStorage SOLVED, рассматривать как верно тоже)
            if last_resp == "3" or last_resp == "1":
                return True, ans, last_resp
        except Exception as exc:
            last_resp = f"ERR:{exc}"
            log.warning("Request error guid=%s answer=%r: %s", guid, ans, exc)
        if pause:
            time.sleep(pause)
    return False, candidates[0] if candidates else "", last_resp


# ---------------- Build solved index ----------------

def load_all_tasks() -> dict:
    """Load fipi_raw/all_tasks.json -> {short_id: task}."""
    with (HERE / "all_tasks.json").open() as f:
        all_tasks = json.load(f)
    return {t["short_id"]: t for t in all_tasks}, {t["guid"]: t for t in all_tasks}


def load_solved() -> dict:
    """Соберём по short_id: {short_id, guid, answer_type, kes_topics, agent_answer_raw, md_block}.
    Исключаем синтетические и развёрнутые ответы."""
    by_sid, by_guid = load_all_tasks()
    solved_map: dict[str, dict] = {}
    for path in sorted(glob.glob(str(HERE / "batches" / "*_solved.json"))):
        try:
            with open(path) as fp:
                items = json.load(fp)
        except Exception as exc:
            log.warning("Skip %s: %s", path, exc)
            continue
        for sol in items:
            if sol.get("is_synthesized"):
                continue
            sid = sol.get("short_id")
            guid = sol.get("guid")
            task = None
            if guid and guid in by_guid:
                task = by_guid[guid]
            elif sid and sid in by_sid:
                task = by_sid[sid]
            if not task:
                continue
            if task.get("is_full_answer"):
                continue
            answer_type = task.get("answer_type")
            if answer_type not in NORMALIZERS:
                continue
            md = sol.get("md_block", "")
            raw = extract_answer_raw(md)
            solved_map[task["short_id"]] = {
                "short_id": task["short_id"],
                "guid": task["guid"],
                "answer_type": answer_type,
                "kes_codes": task.get("kes_codes", []),
                "kes_topics": task.get("kes_topics", []),
                "section_names": task.get("section_names", []),
                "agent_answer_raw": raw,
                "md_block": md,
                "variants_count": len(task.get("variants", [])),
                "source_batch": pathlib.Path(path).name,
            }
    return solved_map


# ---------------- Pipeline ----------------

def verify_task(item: dict, session: requests.Session, pause: float) -> dict:
    """Проверить одну задачу."""
    out = dict(item)
    raw = item.get("agent_answer_raw")
    if not raw:
        out.update({
            "candidates": [],
            "is_correct": False,
            "is_skipped": True,
            "reason": "no_answer_in_md",
            "fipi_response": "",
            "used_answer": "",
        })
        return out
    normalizer = NORMALIZERS[item["answer_type"]]
    candidates = normalizer(raw)
    # Ничего не должно быть пустым
    candidates = [c for c in candidates if c and c.strip()]
    if not candidates:
        out.update({
            "candidates": [],
            "is_correct": False,
            "is_skipped": True,
            "reason": "no_candidates_after_normalize",
            "fipi_response": "",
            "used_answer": "",
        })
        return out
    ok, used, resp = check_one(session, item["guid"], candidates, pause=pause)
    out.update({
        "candidates": candidates,
        "is_correct": ok,
        "is_skipped": False,
        "used_answer": used,
        "fipi_response": resp,
        "reason": "ok" if ok else f"wrong (resp={resp})",
    })
    # Удалим тяжёлый md_block из результата
    out.pop("md_block", None)
    return out


def run(max_workers: int = 8, per_request_pause: float = 0.0, dry: bool = False):
    log.info("=" * 70)
    log.info("FIPI solution verifier")
    solved = load_solved()
    log.info("Auto-checkable solved tasks: %d", len(solved))

    if dry:
        # Только сухой прогон: статистика по нормализации
        from collections import Counter
        no_ans = Counter()
        ok_norm = Counter()
        for item in solved.values():
            at = item["answer_type"]
            raw = item["agent_answer_raw"]
            if not raw:
                no_ans[at] += 1
                continue
            cands = NORMALIZERS[at](raw)
            if cands:
                ok_norm[at] += 1
            else:
                no_ans[at] += 1
        log.info("DRY: no_answer=%s, normalized=%s", dict(no_ans), dict(ok_norm))
        return

    # Каждый поток использует свою сессию (cookies thread-safe — переиспользование одной session работает,
    # но новая на поток быстрее, без блокировок)
    local = threading.local()

    def get_session() -> requests.Session:
        s = getattr(local, "session", None)
        if s is None:
            with _session_lock:
                s = make_session()
            local.session = s
        return s

    results: list[dict] = []
    completed = 0
    correct_count = 0
    wrong_count = 0
    skipped_count = 0
    progress_every = max(50, len(solved) // 25)

    items = list(solved.values())
    started = time.time()
    log.info("Starting threadpool: workers=%d pause=%.2fs tasks=%d", max_workers, per_request_pause, len(items))

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(verify_task, it, get_session(), per_request_pause): it for it in items}
        for fut in as_completed(futures):
            try:
                res = fut.result()
            except Exception as exc:
                it = futures[fut]
                res = dict(it)
                res.update({
                    "is_correct": False,
                    "is_skipped": True,
                    "reason": f"exception:{exc}",
                    "fipi_response": "",
                    "used_answer": "",
                    "candidates": [],
                })
                res.pop("md_block", None)
                log.warning("Exception for %s: %s", it.get("short_id"), exc)
            results.append(res)
            completed += 1
            if res["is_skipped"]:
                skipped_count += 1
            elif res["is_correct"]:
                correct_count += 1
            else:
                wrong_count += 1
            if completed % progress_every == 0 or completed == len(items):
                elapsed = time.time() - started
                rate = completed / elapsed if elapsed else 0
                log.info(
                    "Progress: %d/%d (correct=%d, wrong=%d, skipped=%d) [%.1f tasks/s]",
                    completed, len(items), correct_count, wrong_count, skipped_count, rate,
                )

    save_outputs(results)


def save_outputs(results: list[dict]):
    # Sort by section/kes for stable output
    results.sort(key=lambda r: (r.get("kes_codes") or ["99"])[0])

    full_path = HERE / "verification.json"
    with full_path.open("w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    log.info("Saved %s (%d items)", full_path, len(results))

    wrong = [r for r in results if not r["is_correct"] and not r["is_skipped"]]
    wrong_path = HERE / "wrong_answers.json"
    with wrong_path.open("w", encoding="utf-8") as f:
        json.dump(wrong, f, ensure_ascii=False, indent=2)
    log.info("Saved %s (%d wrong)", wrong_path, len(wrong))

    # Verification map for site UI
    vmap: dict[str, str] = {}
    for r in results:
        sid = r["short_id"]
        if r["is_skipped"]:
            vmap[sid] = "unchecked"
        elif r["is_correct"]:
            vmap[sid] = "verified"
        else:
            vmap[sid] = "wrong"
    map_path = HERE / "verification_map.json"
    with map_path.open("w", encoding="utf-8") as f:
        json.dump(vmap, f, ensure_ascii=False, indent=2, sort_keys=True)
    log.info("Saved %s", map_path)

    # Summary
    write_summary(results)


def write_summary(results: list[dict]):
    total = len(results)
    correct = sum(1 for r in results if r["is_correct"])
    wrong = sum(1 for r in results if not r["is_correct"] and not r["is_skipped"])
    skipped = sum(1 for r in results if r["is_skipped"])

    by_type = defaultdict(lambda: {"total": 0, "correct": 0, "wrong": 0, "skipped": 0})
    by_topic = defaultdict(lambda: {"total": 0, "correct": 0, "wrong": 0, "skipped": 0})
    by_section = defaultdict(lambda: {"total": 0, "correct": 0, "wrong": 0, "skipped": 0})
    skipped_reasons = Counter()

    for r in results:
        at = r["answer_type"]
        by_type[at]["total"] += 1
        if r["is_skipped"]:
            by_type[at]["skipped"] += 1
            skipped_reasons[r.get("reason", "?")] += 1
        elif r["is_correct"]:
            by_type[at]["correct"] += 1
        else:
            by_type[at]["wrong"] += 1
        for code in r.get("kes_codes", [])[:1]:
            by_topic[code]["total"] += 1
            if r["is_skipped"]:
                by_topic[code]["skipped"] += 1
            elif r["is_correct"]:
                by_topic[code]["correct"] += 1
            else:
                by_topic[code]["wrong"] += 1
        for s in (r.get("section_names") or [])[:1]:
            by_section[s]["total"] += 1
            if r["is_skipped"]:
                by_section[s]["skipped"] += 1
            elif r["is_correct"]:
                by_section[s]["correct"] += 1
            else:
                by_section[s]["wrong"] += 1

    lines = []
    pct = lambda a, b: f"{100 * a / b:.1f}%" if b else "—"
    lines.append("=" * 70)
    lines.append("FIPI VERIFICATION SUMMARY")
    lines.append("=" * 70)
    lines.append("")
    lines.append(f"Всего задач 1-й части (auto-checkable): {total}")
    lines.append(f"  ВЕРНО:    {correct:>4}  ({pct(correct, total)})")
    lines.append(f"  НЕВЕРНО:  {wrong:>4}  ({pct(wrong, total)})")
    lines.append(f"  ПРОПУЩЕНО:{skipped:>4}  ({pct(skipped, total)})")
    lines.append("")

    lines.append("ПО ТИПУ ОТВЕТА:")
    for at, st in sorted(by_type.items(), key=lambda x: -x[1]["total"]):
        lines.append(
            f"  {at:<42} total={st['total']:>4}  ok={st['correct']:>4} "
            f"({pct(st['correct'], st['total'])})  wrong={st['wrong']:>3}  skip={st['skipped']:>3}"
        )
    lines.append("")

    lines.append("ПО РАЗДЕЛУ (КЭС):")
    for sec, st in sorted(by_section.items()):
        lines.append(
            f"  {sec:<40} total={st['total']:>4}  ok={st['correct']:>4} "
            f"({pct(st['correct'], st['total'])})  wrong={st['wrong']:>3}  skip={st['skipped']:>3}"
        )
    lines.append("")

    lines.append("ТОП-15 ПОДТЕМ КЭС с ПЛОХИМ соотношением (только где >=5 задач):")
    bad = []
    for code, st in by_topic.items():
        if st["total"] >= 5:
            err_rate = (st["wrong"] + st["skipped"]) / st["total"]
            bad.append((err_rate, code, st))
    bad.sort(reverse=True)
    for err_rate, code, st in bad[:15]:
        lines.append(
            f"  KES {code:<8} total={st['total']:>3}  ok={st['correct']:>3} "
            f"({pct(st['correct'], st['total'])})  wrong={st['wrong']:>3}  skip={st['skipped']:>3}"
        )
    lines.append("")

    lines.append("ПРИЧИНЫ ПРОПУСКОВ:")
    for r, n in skipped_reasons.most_common():
        lines.append(f"  {r}: {n}")
    lines.append("")

    # Sample wrong answers
    wrong_list = [r for r in results if not r["is_correct"] and not r["is_skipped"]]
    import random
    random.seed(42)
    sample = random.sample(wrong_list, min(10, len(wrong_list))) if wrong_list else []
    lines.append(f"СЛУЧАЙНАЯ ВЫБОРКА НЕВЕРНЫХ ({len(sample)} из {len(wrong_list)}):")
    for r in sample:
        kes = "/".join(r.get("kes_codes", []) or ["?"])
        lines.append(
            f"  [{r['short_id']}] type={r['answer_type'][:14]:<14} kes={kes:<8} "
            f"raw='{(r.get('agent_answer_raw') or '')[:30]}' -> sent='{r.get('used_answer','')}' "
            f"resp={r.get('fipi_response','?')}"
        )
    lines.append("")

    out_path = HERE / "verification_summary.txt"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    log.info("Saved summary -> %s", out_path)
    log.info("\n%s", "\n".join(lines))


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--pause", type=float, default=0.0, help="sec between requests inside one task")
    p.add_argument("--dry", action="store_true")
    args = p.parse_args()
    run(max_workers=args.workers, per_request_pause=args.pause, dry=args.dry)
