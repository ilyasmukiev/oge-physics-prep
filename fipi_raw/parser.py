#!/usr/bin/env python3
"""FIPI ОГЭ-физика парсер. Извлекает все 1506 заданий + темы КЭС + картинки.

Output:
  fipi_raw/all_tasks.json       — список всех заданий
  fipi_raw/kes_codes.json       — кодификатор тем
  fipi_raw/images/<guid>/*.gif  — картинки
  fipi_raw/stats.txt            — статистика
  fipi_raw/all_questions_raw.html  — сырой HTML банка (бэкап)
"""

import json
import logging
import os
import pathlib
import re
import sys
import time

import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

PROJ = "B24AFED7DE6AB5BC461219556CCA4F9B"
BASE = "https://oge.fipi.ru"
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent

LOG_PATH = ROOT / "logs" / "parser.log"
LOG_PATH.parent.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("fipi")

IMG_RE = re.compile(r"ShowPictureQ\w*\('(docs/[^']+)'")
MATHML_RE = re.compile(r"<m:math\b.*?</m:math>", re.DOTALL)
SCRIPT_RE = re.compile(r"<script[^>]*>.*?</script>", re.DOTALL)

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0 (parser, study purposes)"})
session.verify = False


def fetch_bank():
    """POST: получить весь банк одним запросом."""
    raw_path = HERE / "all_questions_raw.html"
    if raw_path.exists() and raw_path.stat().st_size > 1_000_000:
        log.info("Использую кешированный all_questions_raw.html (%s байт)", raw_path.stat().st_size)
        return raw_path.read_text(encoding="utf-8")
    log.info("POST /bank/questions.php pagesize=2000 ...")
    resp = session.post(
        f"{BASE}/bank/questions.php",
        data={"search": 1, "pagesize": 2000, "proj": PROJ, "page": 0},
        timeout=120,
    )
    resp.raise_for_status()
    resp.encoding = "windows-1251"
    html = resp.text
    raw_path.write_text(html, encoding="utf-8")
    log.info("Получено %s байт; сохранено в %s", len(html), raw_path)
    return html


def fetch_kes_codes():
    """GET главную, извлечь полный список разделов и подтем."""
    log.info("GET главной страницы для извлечения КЭС-кодов ...")
    resp = session.get(f"{BASE}/bank/index.php?proj={PROJ}", timeout=60)
    resp.encoding = "windows-1251"
    soup = BeautifulSoup(resp.text, "html.parser")

    sections_map = {
        "1": "МЕХАНИЧЕСКИЕ ЯВЛЕНИЯ",
        "2": "ТЕПЛОВЫЕ ЯВЛЕНИЯ",
        "3": "ЭЛЕКТРОМАГНИТНЫЕ ЯВЛЕНИЯ",
        "4": "КВАНТОВЫЕ ЯВЛЕНИЯ",
    }
    sections = {sid: {"id": sid, "name": name, "subtopics": []} for sid, name in sections_map.items()}

    for label in soup.select("ul.dropdown-menu li.dropdown-item label, ul.dropdown-menu label"):
        inp = label.find("input", {"name": "theme"})
        if not inp:
            continue
        code = inp.get("value", "").strip()
        if not code:
            continue
        text = label.get_text(" ", strip=True)
        text = text[len(code):].strip(" . —-")
        if "." in code:
            sec_id = code.split(".", 1)[0]
            if sec_id in sections:
                sections[sec_id]["subtopics"].append({"code": code, "name": text})

    out = {"sections": list(sections.values())}
    out_path = HERE / "kes_codes.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    total_sub = sum(len(s["subtopics"]) for s in out["sections"])
    log.info("Сохранён кодификатор: %d разделов, %d подтем -> %s", len(out["sections"]), total_sub, out_path)
    return out


def parse_tasks(html):
    log.info("Парсинг HTML банка (BeautifulSoup) ...")
    soup = BeautifulSoup(html, "html.parser")
    qblocks = soup.select("div.qblock")
    log.info("Найдено qblock: %d", len(qblocks))

    tasks = []
    for qblock in qblocks:
        short_id_raw = qblock.get("id", "")
        if not short_id_raw or not short_id_raw.startswith("q"):
            continue
        short_id = short_id_raw[1:]

        guid_input = qblock.select_one("input[name='guid']")
        guid = guid_input["value"] if guid_input else None

        body_cell = qblock.select_one("td.cell_0")
        body_html = str(body_cell) if body_cell else ""

        img_paths = IMG_RE.findall(body_html)
        image_urls = [f"{BASE}/{p}" for p in img_paths]
        mathml_fragments = MATHML_RE.findall(body_html)

        text_cleaned = SCRIPT_RE.sub(" [IMG] ", body_html)
        text_cleaned = MATHML_RE.sub(" [FORMULA] ", text_cleaned)
        text_plain = BeautifulSoup(text_cleaned, "html.parser").get_text(" ", strip=True)
        text_plain = re.sub(r"\s+", " ", text_plain).strip()

        is_full = "hide-form" in qblock.get("class", [])
        variants_cell = qblock.select_one("td.varinats-block")
        variants = []
        if variants_cell and not is_full:
            for row in variants_cell.select("tr"):
                inp = row.find("input", {"name": "answer"})
                if not inp:
                    continue
                text_el = row.select_one("p") or row.find_all("td")[-1] if row.find_all("td") else None
                txt = text_el.get_text(" ", strip=True) if text_el else ""
                txt = re.sub(r"\s+", " ", txt)
                variants.append({"value": inp.get("value", ""), "text": txt})

        info = soup.select_one(f"div#i{short_id}")
        kes_topics = []
        answer_type = None
        if info:
            for tr in info.select("tr"):
                name_td = tr.select_one("td.param-name")
                if not name_td:
                    continue
                label = name_td.get_text(" ", strip=True)
                tds = tr.select("td")
                value_td = tds[-1] if tds else None
                if value_td is None:
                    continue
                if "КЭС" in label:
                    divs = value_td.select("div")
                    if divs:
                        kes_topics = [d.get_text(" ", strip=True) for d in divs if d.get_text(strip=True)]
                    else:
                        kes_topics = [value_td.get_text(" ", strip=True)]
                elif label.lower().startswith("тип"):
                    answer_type = value_td.get_text(" ", strip=True)

        kes_codes = []
        for t in kes_topics:
            m = re.match(r"^\s*(\d+(?:\.\d+)?)", t)
            if m:
                kes_codes.append(m.group(1))

        section_ids = sorted({c.split(".", 1)[0] for c in kes_codes})
        section_names_map = {
            "1": "Механические явления",
            "2": "Тепловые явления",
            "3": "Электромагнитные явления",
            "4": "Квантовые явления",
        }

        tasks.append({
            "short_id": short_id,
            "guid": guid,
            "is_full_answer": is_full,
            "answer_type": answer_type,
            "section_ids": section_ids,
            "section_names": [section_names_map.get(s, s) for s in section_ids],
            "kes_codes": kes_codes,
            "kes_topics": kes_topics,
            "text_plain": text_plain,
            "text_html": body_html,
            "image_urls": image_urls,
            "mathml": mathml_fragments,
            "variants": variants,
        })

    log.info("Распарсено заданий: %d", len(tasks))
    return tasks


def download_images(tasks):
    img_root = HERE / "images"
    img_root.mkdir(exist_ok=True)
    total = sum(len(t["image_urls"]) for t in tasks)
    log.info("Будет скачано картинок: %d (с пропуском уже существующих)", total)

    count_done = 0
    count_new = 0
    count_fail = 0
    for t in tasks:
        if not t["image_urls"]:
            continue
        guid = t["guid"] or t["short_id"]
        out_dir = img_root / guid
        out_dir.mkdir(exist_ok=True)
        local_paths = []
        for i, url in enumerate(t["image_urls"], 1):
            fname = url.rsplit("/", 1)[-1]
            out = out_dir / fname
            if out.exists() and out.stat().st_size > 0:
                local_paths.append(str(out.relative_to(HERE)))
                count_done += 1
                continue
            try:
                r = session.get(
                    url,
                    headers={"Referer": f"{BASE}/bank/questions.php?proj={PROJ}"},
                    timeout=30,
                )
                if r.status_code == 200 and len(r.content) > 0:
                    out.write_bytes(r.content)
                    local_paths.append(str(out.relative_to(HERE)))
                    count_new += 1
                    if count_new % 50 == 0:
                        log.info("  скачано новых картинок: %d / fail: %d", count_new, count_fail)
                else:
                    log.warning("  не удалось скачать %s (status=%s, len=%s)", url, r.status_code, len(r.content))
                    count_fail += 1
                time.sleep(0.05)
            except Exception as exc:
                log.warning("  exception при %s: %s", url, exc)
                count_fail += 1
        t["local_images"] = local_paths

    log.info("Картинки: existed=%d, downloaded=%d, failed=%d", count_done, count_new, count_fail)


def save_outputs(tasks):
    out_path = HERE / "all_tasks.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)
    log.info("Сохранён all_tasks.json: %s байт", out_path.stat().st_size)

    stats_path = HERE / "stats.txt"
    type_counts = {}
    section_counts = {}
    with_images = 0
    with_mathml = 0
    full_count = 0
    for t in tasks:
        type_counts[t["answer_type"] or "?"] = type_counts.get(t["answer_type"] or "?", 0) + 1
        for s in t["section_names"]:
            section_counts[s] = section_counts.get(s, 0) + 1
        if t["image_urls"]:
            with_images += 1
        if t["mathml"]:
            with_mathml += 1
        if t["is_full_answer"]:
            full_count += 1

    lines = [
        f"Всего заданий: {len(tasks)}",
        f"С картинками: {with_images} ({100*with_images/max(1,len(tasks)):.1f}%)",
        f"С MathML формулами: {with_mathml} ({100*with_mathml/max(1,len(tasks)):.1f}%)",
        f"Развёрнутый ответ (2-я часть): {full_count}",
        "",
        "По типу ответа:",
    ]
    for k, v in sorted(type_counts.items(), key=lambda x: -x[1]):
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append("По разделам:")
    for k, v in sorted(section_counts.items(), key=lambda x: -x[1]):
        lines.append(f"  {k}: {v}")
    stats_path.write_text("\n".join(lines), encoding="utf-8")
    log.info("Статистика записана в %s", stats_path)
    log.info("\n%s", "\n".join(lines))


def main():
    log.info("=" * 70)
    log.info("Старт парсера FIPI ОГЭ-физика")
    fetch_kes_codes()
    html = fetch_bank()
    tasks = parse_tasks(html)
    download_images(tasks)
    save_outputs(tasks)
    log.info("Готово.")


if __name__ == "__main__":
    main()
