#!/usr/bin/env python3
"""
OGE corpus broken-task auditor.
Produces:
  - broken_tasks.json
  - broken_tasks_summary.csv
  - missing_images_to_fetch.json
  - auto_fixed_tables.json
  - ../logs/audit.log
"""

import json
import glob
import csv
import os
import re
import logging
from html.parser import HTMLParser

# ── paths ──────────────────────────────────────────────────────────────────────
BASE = "/Users/nnn/oge 16may/fipi_raw"
LOG_PATH = "/Users/nnn/oge 16may/logs/audit.log"

os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH, mode="w", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("audit")

# ── section → topic_dir mapping ───────────────────────────────────────────────
SECTION_TO_DIR = {
    "1": "01_mechanics",
    "2": "02_thermodynamics",
    "3": "03_electromagnetism",
    "4": "04_optics_nuclear",
}
# fallback from section_names keywords
NAME_TO_DIR = {
    "механич": "01_mechanics",
    "тепловы": "02_thermodynamics",
    "термодин": "02_thermodynamics",
    "электромагн": "03_electromagnetism",
    "электрич": "03_electromagnetism",
    "оптик": "04_optics_nuclear",
    "ядерн": "04_optics_nuclear",
    "атомн": "04_optics_nuclear",
    "квантов": "04_optics_nuclear",
}


def section_to_dir(task):
    sec_ids = task.get("section_ids") or []
    if sec_ids:
        sid = str(sec_ids[0])
        if sid in SECTION_TO_DIR:
            return SECTION_TO_DIR[sid]
    sec_names = task.get("section_names") or []
    for name in sec_names:
        nl = name.lower()
        for kw, d in NAME_TO_DIR.items():
            if kw in nl:
                return d
    return "unknown"


# ── HTML table → markdown converter ───────────────────────────────────────────
class TableExtractor(HTMLParser):
    """Extracts ALL <table> blocks from HTML and converts to markdown."""

    def __init__(self):
        super().__init__()
        self.tables = []           # finished tables (list of list of str)
        self._in_table = False
        self._rows = []
        self._current_row = []
        self._current_cell = []
        self._depth = 0            # nested table depth

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self._depth == 0:
                self._rows = []
            self._depth += 1
        elif tag in ("tr",) and self._depth == 1:
            self._current_row = []
        elif tag in ("td", "th") and self._depth == 1:
            self._current_cell = []

    def handle_endtag(self, tag):
        if tag == "table":
            self._depth -= 1
            if self._depth == 0:
                self.tables.append(self._rows[:])
                self._rows = []
        elif tag == "tr" and self._depth == 1:
            if self._current_row:
                self._rows.append(self._current_row[:])
            self._current_row = []
        elif tag in ("td", "th") and self._depth == 1:
            cell_text = " ".join("".join(self._current_cell).split())
            self._current_row.append(cell_text)
            self._current_cell = []

    def handle_data(self, data):
        if self._depth >= 1 and self._current_cell is not None:
            self._current_cell.append(data)

    def handle_entityref(self, name):
        entities = {"nbsp": " ", "lt": "<", "gt": ">", "amp": "&", "quot": '"'}
        if self._depth >= 1:
            self._current_cell.append(entities.get(name, ""))

    def handle_charref(self, name):
        if self._depth >= 1:
            try:
                if name.startswith("x"):
                    ch = chr(int(name[1:], 16))
                else:
                    ch = chr(int(name))
                self._current_cell.append(ch)
            except Exception:
                pass


def table_rows_to_md(rows):
    """Convert list-of-list rows to a markdown table string."""
    if not rows:
        return ""
    # normalise column count
    max_cols = max(len(r) for r in rows)
    normed = [r + [""] * (max_cols - len(r)) for r in rows]

    col_widths = [max(len(normed[ri][ci]) for ri in range(len(normed)))
                  for ci in range(max_cols)]
    col_widths = [max(w, 3) for w in col_widths]

    def fmt_row(r):
        return "| " + " | ".join(cell.ljust(col_widths[i]) for i, cell in enumerate(r)) + " |"

    lines = [fmt_row(normed[0])]
    lines.append("| " + " | ".join("-" * w for w in col_widths) + " |")
    for row in normed[1:]:
        lines.append(fmt_row(row))
    return "\n".join(lines)


def extract_tables_from_html(html):
    """Returns list of markdown table strings extracted from HTML."""
    parser = TableExtractor()
    parser.feed(html or "")
    results = []
    for rows in parser.tables:
        # skip trivial single-cell tables (layout wrappers)
        if len(rows) <= 1 and (not rows or len(rows[0]) <= 1):
            continue
        md = table_rows_to_md(rows)
        if md:
            results.append(md)
    return results


# ── detection regexes ─────────────────────────────────────────────────────────
RE_TABLE_MENTION = re.compile(
    r"(в\s+таблиц[еуи]|представлен[ыа]\s+в\s+таблиц|данны[ех]\s+таблиц|"
    r"из\s+таблиц|таблиц[уе]\s+[0-9]|следующ[аяие]+\s+таблиц|"
    r"приведённ[аяые]+\s+в\s+таблиц|результаты.*таблиц|заполнит[ье]\s+таблиц|"
    r"данные\s+таблиц|в\s+приведённой\s+таблиц|значения.*таблиц)",
    re.I,
)

RE_IMAGE_MENTION = re.compile(
    r"(см\.\s*рис|на\s+рисунк[еи]|рисунок\s+\d|на\s+граф[иeе]к[еи]|"
    r"приведённ[аяые]+\s+схем[еа]|приведённ[аяые]+\s+рисунк|"
    r"по\s+граф[иeе]к[уе]|из\s+граф[иeе]к[аеу]|на\s+схем[еа]|"
    r"по\s+рисунк[ую]|см\.\s*граф|рисунок\s+показ|граф[иe]к\s+завис)",
    re.I,
)

RE_FORMULA_VAR = re.compile(
    r"\b(ядра?\s+[A-ZА-Я]\b|элемент[а-я]*\s+[A-ZА-Я]\b|"
    r"нуклид[а-я]*\s+[A-ZА-Я]\b|изотоп[а-я]*\s+[A-ZА-Я]\b|"
    r"реакци[яи].*[A-ZА-Я]\s*→|→.*[A-ZА-Я]\s*\+|"
    r"α-распад[а-я]*.*[A-ZА-Я]|β-распад[а-я]*.*[A-ZА-Я]|"
    r"γ-излучени[яе].*[A-ZА-Я])",
    re.I,
)

# "flat table" detector: header tokens + numeric values all on one line
RE_FLAT_TABLE = re.compile(
    r"[A-ZА-Яa-zа-я₀₁₂₃₄₅₆₇₈₉]+\s*,\s*[А-Яа-яA-Za-z/²³°]+\s+"
    r"[A-ZА-Яa-zа-я₀₁₂₃₄₅₆₇₈₉]+\s*,\s*[А-Яа-яA-Za-z/²³°]+",
    re.I,
)


def has_md_table(md):
    return bool(md) and "|" in md and "---" in md


def is_flat_table(text, md):
    """True when text mentions table AND md has no proper markdown table."""
    if RE_TABLE_MENTION.search(text or ""):
        if not has_md_table(md or ""):
            return True
        # also check if flat token pattern present even when table exists
        if RE_FLAT_TABLE.search(md or ""):
            return True
    return False


# ── load data ─────────────────────────────────────────────────────────────────
log.info("Loading all_tasks.json …")
with open(os.path.join(BASE, "all_tasks.json"), encoding="utf-8") as f:
    all_tasks = json.load(f)

log.info("Loading solved batches …")
solved_map = {}  # short_id -> solved item
for fpath in sorted(glob.glob(os.path.join(BASE, "batches", "*_solved.json"))):
    with open(fpath, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        for item in data:
            sid = item.get("short_id")
            if sid:
                solved_map[sid] = item
    elif isinstance(data, dict):
        for sid, item in data.items():
            solved_map[sid] = item

log.info("  %d tasks in all_tasks.json", len(all_tasks))
log.info("  %d solved items loaded", len(solved_map))

# ── main audit loop ────────────────────────────────────────────────────────────
broken = []
auto_fixed = []
missing_images = []

stats = {
    "table_lost": 0,
    "missing_image": 0,
    "missing_data": 0,
    "broken_formula": 0,
    "auto_fixed_table": 0,
}

log.info("Starting audit …")

for task in all_tasks:
    sid = task["short_id"]
    guid = task.get("guid", "")
    text_plain = task.get("text_plain") or ""
    text_html = task.get("text_html") or ""
    image_urls = task.get("image_urls") or []
    local_images = task.get("local_images") or []
    kes_codes = task.get("kes_codes") or []
    kes_topics = task.get("kes_topics") or []

    kes = kes_codes[0] if kes_codes else ""
    topic_dir = section_to_dir(task)

    # get md_block from solved map
    solved = solved_map.get(sid)
    md_block = (solved.get("md_block") or "") if solved else ""
    difficulty = (solved.get("difficulty") or "unknown") if solved else "unknown"

    has_images = bool(image_urls or local_images)
    html_has_table = "<table" in text_html.lower()

    # ── detect problem types ───────────────────────────────────────────────────

    problem_type = None
    suggested_fix = None

    # 1. table_lost: mentions table, html has table, but md has no proper table
    if html_has_table and RE_TABLE_MENTION.search(text_plain):
        if not has_md_table(md_block):
            problem_type = "table_lost"
            stats["table_lost"] += 1
            suggested_fix = "rerun_with_html"
        elif RE_FLAT_TABLE.search(md_block):
            # table rendered but still flat-looking
            problem_type = "table_lost"
            stats["table_lost"] += 1
            suggested_fix = "rerun_with_html"

    # 2. missing_image: mentions image/graph/scheme but no image attached
    if problem_type is None and RE_IMAGE_MENTION.search(text_plain) and not has_images:
        problem_type = "missing_image"
        stats["missing_image"] += 1
        suggested_fix = "need_image_from_fipi"

    # 3. missing_data: table mentioned, no html table, no image, md has no table
    if problem_type is None and RE_TABLE_MENTION.search(text_plain):
        if not html_has_table and not has_images and not has_md_table(md_block):
            problem_type = "missing_data"
            stats["missing_data"] += 1
            suggested_fix = "manual_check"

    # 4. broken_formula: nuclear reaction variable X/Y/Z without image
    if problem_type is None and RE_FORMULA_VAR.search(text_plain) and not has_images:
        problem_type = "broken_formula"
        stats["broken_formula"] += 1
        suggested_fix = "need_image_from_fipi"

    if problem_type is None:
        continue  # task is OK

    # ── build broken entry ─────────────────────────────────────────────────────
    entry = {
        "short_id": sid,
        "guid": guid,
        "topic_dir": topic_dir,
        "kes": kes,
        "level": difficulty,
        "problem_type": problem_type,
        "current_md_block": md_block[:500],
        "orig_text_plain": text_plain[:500],
        "has_orig_image_urls": bool(image_urls),
        "html_has_table": html_has_table,
        "suggested_fix": suggested_fix,
    }
    broken.append(entry)

    # ── auto-fix tables ────────────────────────────────────────────────────────
    if problem_type == "table_lost" and html_has_table:
        md_tables = extract_tables_from_html(text_html)
        if md_tables:
            # insert first real data table into md_block
            # find table mention position and insert after the sentence
            table_md = "\n\n".join(md_tables)
            # replace flat inline table tokens or append
            if md_block:
                # try to inject after the sentence that mentions table
                new_md = md_block
                m = RE_TABLE_MENTION.search(new_md)
                if m:
                    # find end of that sentence
                    period_pos = new_md.find(".", m.end())
                    newline_pos = new_md.find("\n", m.end())
                    insert_pos = min(
                        p for p in [period_pos, newline_pos, len(new_md)] if p != -1
                    ) + 1
                    new_md = new_md[:insert_pos] + "\n\n" + table_md + "\n\n" + new_md[insert_pos:]
                else:
                    new_md = new_md + "\n\n" + table_md
            else:
                new_md = table_md

            auto_fixed.append({"short_id": sid, "new_md_block": new_md})
            stats["auto_fixed_table"] += 1
            log.info("  AUTO-FIXED table: %s", sid)

    # ── missing images list ────────────────────────────────────────────────────
    if suggested_fix == "need_image_from_fipi":
        # construct FIPI image URL pattern
        url_pattern = f"https://oge.fipi.ru/docs/*/questions/{guid}/*"
        missing_images.append({
            "short_id": sid,
            "guid": guid,
            "image_url_pattern": url_pattern,
            "why_needed": problem_type,
        })

log.info("Audit complete. Broken tasks found: %d", len(broken))
log.info("  table_lost:     %d", stats["table_lost"])
log.info("  missing_image:  %d", stats["missing_image"])
log.info("  missing_data:   %d", stats["missing_data"])
log.info("  broken_formula: %d", stats["broken_formula"])
log.info("  auto_fixed:     %d", stats["auto_fixed_table"])

# ── write outputs ──────────────────────────────────────────────────────────────
out_broken = os.path.join(BASE, "broken_tasks.json")
with open(out_broken, "w", encoding="utf-8") as f:
    json.dump(broken, f, ensure_ascii=False, indent=2)
log.info("Written: %s (%d entries)", out_broken, len(broken))

out_csv = os.path.join(BASE, "broken_tasks_summary.csv")
with open(out_csv, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["short_id", "topic", "kes", "level", "problem_type", "suggested_fix"])
    writer.writeheader()
    for b in broken:
        writer.writerow({
            "short_id": b["short_id"],
            "topic": b["topic_dir"],
            "kes": b["kes"],
            "level": b["level"],
            "problem_type": b["problem_type"],
            "suggested_fix": b["suggested_fix"],
        })
log.info("Written: %s", out_csv)

out_missing = os.path.join(BASE, "missing_images_to_fetch.json")
with open(out_missing, "w", encoding="utf-8") as f:
    json.dump(missing_images, f, ensure_ascii=False, indent=2)
log.info("Written: %s (%d entries)", out_missing, len(missing_images))

out_fixed = os.path.join(BASE, "auto_fixed_tables.json")
with open(out_fixed, "w", encoding="utf-8") as f:
    json.dump(auto_fixed, f, ensure_ascii=False, indent=2)
log.info("Written: %s (%d entries)", out_fixed, len(auto_fixed))

# ── print summary ──────────────────────────────────────────────────────────────
print("\n=== AUDIT SUMMARY ===")
print(f"Total tasks scanned:        {len(all_tasks)}")
print(f"Total broken/incomplete:    {len(broken)}")
print(f"  table_lost (слилась):     {stats['table_lost']}")
print(f"  missing_image:            {stats['missing_image']}")
print(f"  missing_data:             {stats['missing_data']}")
print(f"  broken_formula:           {stats['broken_formula']}")
print(f"Auto-fixed tables:          {stats['auto_fixed_table']}")
print(f"Need image from FIPI:       {len(missing_images)}")
manual = len(broken) - stats['auto_fixed_table'] - len(missing_images)
print(f"Need manual check:          {max(0, manual)}")
print("=====================")
