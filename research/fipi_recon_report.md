# FIPI ОГЭ-Физика — Карта сайта и рекомендации по парсингу

URL банка: https://oge.fipi.ru/bank/index.php?proj=B24AFED7DE6AB5BC461219556CCA4F9B
Дата разведки: 2026-05-16
ID проекта (PROJ): `B24AFED7DE6AB5BC461219556CCA4F9B`

---

## 1. Технологии сайта

| Что | Значение |
|---|---|
| Сервер | PHP (классический LAMP). Файлы `.php` (index.php, questions.php, solve.php, delete.php, show_media.php, tracelink.php) |
| Charset | **windows-1251** (CP-1251!), декларация `<meta http-equiv="Content-Type" content="text/html; charset=windows-1251">`. Это **критично**: при сохранении файлов и сравнении нужно конвертировать в UTF-8 (`iconv -f WINDOWS-1251 -t UTF-8`) |
| HTTP-статус | 200 OK всегда. Без 403/429/Cloudflare. Без редиректов |
| Cloudflare | НЕТ. Сервер свой (нет cf-ray, нет cf-cache-status) |
| HTTPS | Да, валидный сертификат |
| Cookies | `PHPSESSID` (HttpOnly) + `session-cookie` (HttpOnly). Обе ставятся автоматически. Для просмотра/скачивания заданий cookies НЕ обязательны (проверено: POST с `-c cookies.txt` и без него — одинаковый результат). Сессия 24ч. Cookies могут пригодиться только для функции «Решить»/«В избранное» |
| CSRF | Есть `crtm` (timestamp), но используется только для функции «Решить» (POST на `solve.php`). Для чтения банка заданий НЕ требуется |
| User-Agent | Любой подходит, в т.ч. `curl/7.x`. Я использовал `Mozilla/5.0`. Бан не замечен |
| Rate-limit | Не обнаружен. Делал ~20 быстрых запросов подряд — все 200 OK. Скачивание полного банка одним POST (~7.5 MB) сработало с первого раза |
| JS-рендеринг | **НЕ требуется** для чтения текста заданий. Сервер возвращает готовый HTML со всем содержимым. JS используется только для: (а) MathJax-рендеринга MathML в браузере; (б) функций «Решить»/«Избранное» (AJAX-проверка ответа); (в) пагинации (iframe `questions_container`) |
| SPA | НЕТ. Классический server-side rendering. Главная страница `index.php` содержит фильтры + `<iframe src="questions.php?...">`, всё остальное — обычный POST-форма |
| MathJax | Версия 4 (`/lib/mml/mathjax-4/mml-chtml.js`). Формулы приходят как inline-MathML (`<m:math>...</m:math>`), браузер их рендерит. **Парсер должен сохранять MathML как есть** — это XML, его можно конвертировать в LaTeX отдельным шагом (через python `lxml`+XSLT или библиотеку `mathml2latex`) |

### Ключевые эндпоинты

| Endpoint | Метод | Назначение |
|---|---|---|
| `/bank/index.php?proj=PROJ` | GET | Главная — фильтры + iframe |
| `/bank/questions.php` | POST/GET | Возвращает HTML-список заданий (это наш основной эндпоинт) |
| `/docs/PROJ/questions/{GUID}/{filename}` | GET | Скачивание картинок (без авторизации) |
| `/bank/solve.php` | POST AJAX | Проверка ответа — НЕ нужен парсеру |
| `/bank/tracelink.php` | GET | Внутренние ссылки — игнорируем |

JSON-API **нет**. Всё через HTML.

---

## 2. Структура списка заданий (`questions.php`)

### POST-параметры формы (`<form id="filters_request" action="questions.php" method="post">`)

| Параметр | Тип | Назначение | Примеры |
|---|---|---|---|
| `search` | int | Всегда `1` | `1` |
| `proj` | string | GUID проекта | `B24AFED7DE6AB5BC461219556CCA4F9B` |
| `pagesize` | int | Размер страницы. **Лимит ≈ 500**, при 2000 сервер всё равно отдаёт ВСЕ задания одной страницей (7.5 MB). При 500 — стандартно. При 10 — дефолт сайта | `10`, `100`, `500`, `2000` |
| `page` | int | **0-индексная** пагинация! `page=0` — первая, `page=1` — вторая и т.д. (если просить `page=4` при pagesize=500 — придёт пустая страница) | `0` |
| `theme` | string | Фильтр по теме КЭС (можно через запятую: `1.1,1.2,3`). Пусто = все | `1.1`, `3`, `1.1,1.2` |
| `qkind` | string | Тип ответа (см. ниже). Пусто = все | `ILI_STD_SELECTONE` |
| `qlevel` | string | Уровень сложности (не используется в ОГЭ) | — |
| `qsstruct`, `qpos`, `qid`, `zid`, `blind` | string | Дополнительные фильтры (по номеру задания и т.п.) | — |
| `solved`, `favorite` | string | Решено / в избранном (требует localStorage, обычно пусто) | — |

### Типы заданий (qkind)

| qkind | Кол-во | Описание | Пример формы |
|---|---|---|---|
| `ILI_STD_SELECTONE` | **193** | Выбор 1 из 4 (классические тестовые 1) | `<input type="radio" name="answer" value="1..4">` |
| `ILI_STD_SELECTN` | 169 | Выбор N из 4-6 (множественный выбор) | `<input type="checkbox" name="answer">` |
| `ILI_STD_SHORT` | **554** | Краткий ответ (число/слово) | `<input type="text" name="answer">` |
| `ILI_STD_FULL` | **407** | Развёрнутый ответ (без проверки) — `qblock hide-form` | textarea + file upload |
| `ILI_EXT_TXTPARTCHOICE` | 62 | Расстановка терминов | drag-n-drop |
| `ILI_EXT_ACCORD` | 121 | Установление соответствия (таблица) | matchup |

**Всего: 1506 уникальных GUID** (verified — `grep -oE 'name="guid" value="[A-Fa-f0-9]+"' | sort -u | wc -l` = 1506).
Из них для парсера 1-й части ОГЭ (ОГЭ 1-я часть = краткий ответ + выбор) актуальны:
`SELECTONE (193) + SELECTN (169) + SHORT (554) + TXTPARTCHOICE (62) + ACCORD (121) = 1099` заданий.
`FULL (407)` — это «2-я часть» (развёрнутый, расчётные задачи).

### Селектор одного задания

Каждое задание — **ДВА соседних div'а** в DOM (плоский список, не вложенный!):

```html
<div class="qblock" id='qXXXXXX'>    <!-- 6 hex chars короткий ID (отображается пользователю) -->
   <form id="checkformXXXXXX">
       <input type="Hidden" name="guid" value="FULLGUID32CHARS">
       <TABLE>
           <TR><TD class='cell_0'>  ТЕКСТ ЗАДАНИЯ ВНУТРИ p.MsoNormal  </TD></TR>
           <TR><TD class='varinats-block'>  ВАРИАНТЫ ОТВЕТА  </TD></TR>
       </TABLE>
   </form>
</div>
<div id='iXXXXXX'>                    <!-- метаданные той же задачи (i = info) -->
   <div class="task-header-panel">
       <div class="task-info-content">
           <table>
               <tr><td class="param-name">КЭС:</td><td class="param-row">
                   <div>1.24 Механические колебания...</div>     <!-- темы КЭС, может быть несколько -->
                   <div>1.27 Механические волны...</div>
               </td></tr>
               <tr><td class="param-name">Тип ответа:</td><td>Краткий ответ</td></tr>
           </table>
       </div>
       <div class="id-text">Номер: <span class="canselect">XXXXXX</span></div>
   </div>
</div>
```

**ВАЖНО**: задания НЕ вложены друг в друга — они идут плоским списком на странице. Связь задачи (qblock) и её метаданных (i-блок) — по короткому 6-символьному ID в `id='qXXXXXX'` и `id='iXXXXXX'`. Полный 32-символьный GUID — внутри `<input name="guid" value="...">`. И GUID, и shortId — стабильные.

`qblock hide-form` — это задания без формы (развёрнутый ответ ILI_STD_FULL).

### CSS-селекторы (для BeautifulSoup)

```python
# Все задания на странице
tasks = soup.select("div.qblock")

# Внутри одного задания:
task = tasks[0]
short_id = task["id"][1:]                                              # "F9A24C" из "qF9A24C"
full_guid = task.select_one("input[name='guid']")["value"]            # 32-char hex
# текст условия:
body_cell = task.select_one("td.cell_0")                              # содержит весь HTML текста+картинок+MathML
# варианты ответа (radio/text/checkbox):
variants_cell = task.select_one("td.varinats-block")                  # содержит inputs
# проверка: hide-form означает «развёрнутый ответ»
is_full = "hide-form" in task.get("class", [])

# Метаданные (соседний div #iXXXXXX, ищем по ID)
info = soup.select_one(f"div#i{short_id}")
kes_topics = [d.get_text(strip=True) for d in info.select("td.param-row div")]
answer_type = info.select("td.param-name + td")[1].get_text(strip=True)  # 2-й <td> = тип ответа
```

### Количество заданий

Общее количество извлекается из встроенного JS:
```javascript
window.parent.setQCount(1506, 2, 10);  // (count, page+1, pagesize)
```

Regex для извлечения: `setQCount\((\d+)`

---

## 3. Структура одного задания

### Текст условия

Находится в `<td class='cell_0'>`. Это **HTML-фрагмент** с:
- Параграфами `<p class="MsoNormal">` или `<p class=MsoNormal>` (Word-стиль, без кавычек)
- Таблицами вариантов `<table class="MsoNormalTable">`
- MathML-формулами `<m:math>...<m:semantics>...<m:mfrac>...</m:math>`
- Картинками через JS: `<script>ShowPictureQ('docs/PROJ/questions/GUID/имяфайла.gif');</script>`
- HTML-сущностями (`&nbsp;`, `&plusmn;`, `&deg;`, кириллицей через `&#x043C;`)

### Картинки — критическая часть

Изображения вставляются через `document.write` из JS-функций. **При парсинге простым HTML-парсером картинки не видны как `<img>`** — они спрятаны в JS-вызовах. Поэтому пользователь раньше получал «оторванные» картинки.

#### Все варианты JS-функций показа картинок:

| Функция | Аргументы | Как обрабатывать |
|---|---|---|
| `ShowPictureQ('docs/...path.ext')` | 1 путь | Просто извлечь путь — это URL картинки |
| `ShowPictureQBL('path','hint',h,bl)` | путь + baseline | То же, путь = 1-й аргумент |
| `ShowPictureQ2WH('path1','path2','hint',w,h)` | большая + thumbnail | Брать `path1` (full-size). `path2` — thumbnail |
| `ShowPictureQ3('path1','path2','hint')` | оригинал + альт | Аналогично, `path1` основная |
| `ShowPictureQ3WH(...)` | алиас на Q2WH | То же |
| `ShowPictureQGX2(img,xml)` | картинка + XGraphic XML | Графики; брать `img` |

В банке ОГЭ-физика встречаются **только `ShowPictureQ`** (676 вхождений в выгрузке). Простой regex:

```python
import re
IMG_RE = re.compile(r"ShowPictureQ\w*\('(docs/[^']+)'")
for img_path in IMG_RE.findall(cell_html):
    full_url = "https://oge.fipi.ru/" + img_path
```

#### URL-паттерн картинок

```
https://oge.fipi.ru/docs/{PROJ_GUID}/questions/{TASK_GUID}/xs3qstsrc{TASK_GUID}_{N}_{TIMESTAMP}.{ext}
```

Пример: `https://oge.fipi.ru/docs/B24AFED7DE6AB5BC461219556CCA4F9B/questions/02B150B07719966F49C3C5E214435444/xs3qstsrc02B150B07719966F49C3C5E214435444_1_1643800812.gif`

Где:
- `{TASK_GUID}` — тот самый 32-символьный GUID задания (из `<input name="guid">`). **Это и есть связь картинки с задачей!**
- `{N}` — порядковый номер ресурса в задании (1, 2, 3...; иногда 10, 16)
- `{TIMESTAMP}` — Unix timestamp загрузки в систему
- `{ext}` — `gif`, `jpg`, `png` (всего: png=304, jpg=241, gif=131; ~676 изображений на 1506 заданий — то есть **~45% заданий имеют картинку**)

**Скачивание**: обычный GET без auth. Я проверил — HTTP 200, корректный image. Cookies НЕ нужны, но рекомендую отправлять `Referer: https://oge.fipi.ru/bank/questions.php?proj=...` для вежливости.

#### Привязка картинки к заданию

**Несколько способов** (расположены по надёжности):

1. **По GUID в URL**: имя файла содержит `TASK_GUID`. Сопоставление 1-в-1.
2. **По позиции в DOM**: картинка находится внутри `<td class='cell_0'>` той же задачи. Используя BeautifulSoup парсим cell_0 для каждого qblock — все JS-вызовы там «принадлежат» этой задаче.
3. **Иногда GUID в имени файла НЕ совпадает с GUID задачи** (исключение — задание `1AAA01FF6D4BB56743E380D37A9D727A` имеет картинку `xs3qstsrc2D6DB02F904AA8CC4C6CAF35C5CD25AC_...gif` — старый GUID реюзается). Поэтому **способ #2 (по DOM) надёжнее**.

### Варианты ответа (`<td class='varinats-block'>`)

| qkind | Что в varinats-block |
|---|---|
| `SELECTONE` (radio) | `<table class="distractors-table">` с 4 `<tr>`, каждый = `<input type="radio" id="answerN" name="answer" value="N">` + `<p>текст варианта</p>` |
| `SELECTN` (checkbox) | То же, но `type="checkbox"` |
| `SHORT` (текст) | `<input type=text name="answer" size=40>` (иногда с подписями типа «дптр», «м/с», «в ___ раз(а)») |
| `FULL` | `&nbsp;` (нет полей) |
| `ACCORD` | Таблица сопоставления |
| `TXTPARTCHOICE` | Расстановка терминов |

### Формулы

В банке ОГЭ-физика формулы **MathML** (Presentation MathML с пространством имён `m:`). Пример:

```html
<m:math>
  <m:mstyle displaystyle="true">
    <m:semantics>
      <m:mrow>
        <m:mfrac>
          <m:mtext>&#x043C;</m:mtext>  <!-- м -->
          <m:mtext>&#x0441;</m:mtext>  <!-- с -->
        </m:mfrac>
      </m:mrow>
    </m:semantics>
  </m:mstyle>
</m:math>
```

= «м/с». Кириллица закодирована как HTML-entity (`&#x043C;` = м).

**492 MathML-вхождения** на 1506 заданий (~33%). Часто простые единицы измерения (м/с, кг·м²) и дроби.

Стратегия для парсера:
1. **Сохранять сырые `<m:math>...</m:math>` как есть в БД** — это валидный XML, можно показать через MathJax на фронтенде
2. Опционально конвертировать в LaTeX через `mathml2latex` или `lxml + XSLT`
3. Для plain-text fallback: вытащить `<m:mtext>` и заменить буквами; для дроби `<m:mfrac>num/den</m:mfrac>` → `num/den`

### Отдельной страницы задания НЕТ

Каждое задание полностью самодостаточно в одном `<div class="qblock">`. Нет «детальной» страницы. Это упрощает: один POST на questions.php — и **все 1506 заданий** в одном HTML (7.5 MB).

---

## 4. Темы / Разделы (КЭС — кодификатор элементов содержания)

Извлечены из `<form id='filters'>` главной страницы. Иерархия: 4 раздела (1-4) → 75-83 подтемы (1.1, 1.2, ..., 4.7).

### 4 главных раздела (фильтр верхнего уровня)

| ID | Название |
|---|---|
| 1 | МЕХАНИЧЕСКИЕ ЯВЛЕНИЯ |
| 2 | ТЕПЛОВЫЕ ЯВЛЕНИЯ |
| 3 | ЭЛЕКТРОМАГНИТНЫЕ ЯВЛЕНИЯ |
| 4 | КВАНТОВЫЕ ЯВЛЕНИЯ |

### Подтемы (87 значений theme в форме)

Полный список — в `fipi_index_raw.html` в `<form id='filters'>` (dropdown-menu). Структура: 1.1...1.31, 2.1...2.17, 3.1...3.28, 4.1...4.7.

Примеры (для сопоставления с темами видео):
- `1.1` Механическое движение. Материальная точка. Система отсчёта. Относительность движения
- `1.2` Равномерное и неравномерное движение. Средняя скорость
- `1.10` Второй закон Ньютона
- `2.8` Нагревание и охлаждение тел. Количество теплоты. Удельная теплоёмкость
- `3.8` Закон Ома для участка электрической цепи
- `3.21` Закон отражения света. Плоское зеркало
- `4.1` Радиоактивность. Альфа-, бета-, гамма-излучения
- ...

**Извлечение программно**:

```python
soup = BeautifulSoup(index_html, "html.parser")
themes = {}
for label in soup.select("ul.dropdown-menu li.dropdown-item label"):
    inp = label.find("input", {"name": "theme"})
    if inp:
        code = inp["value"]                                # "1.1"
        text = label.get_text(strip=True).removeprefix(code).strip()
        themes[code] = text
```

В метаданных каждого задания (блок `<div id='iXXXXXX'>`) указаны темы КЭС — иногда несколько. Это **связь N:M** (задание ↔ темы).

---

## 5. Стратегия парсинга — рекомендуемый код

### Шаг 1: получить весь банк одним запросом

```python
import requests
from bs4 import BeautifulSoup
import re

PROJ = "B24AFED7DE6AB5BC461219556CCA4F9B"
BASE = "https://oge.fipi.ru"

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0 (parser)"})

# Один POST вытягивает ВСЕ задания (7.5 MB, ~5-10 сек)
resp = session.post(
    f"{BASE}/bank/questions.php",
    data={"search": 1, "pagesize": 2000, "proj": PROJ, "page": 0},
    timeout=60,
)
resp.encoding = "windows-1251"     # КРИТИЧНО!
html = resp.text                   # уже UTF-8 строка
```

### Шаг 2: распарсить задания

```python
soup = BeautifulSoup(html, "html.parser")
tasks = []
for qblock in soup.select("div.qblock"):
    short_id = qblock.get("id", "")[1:]                            # "F9A24C"
    if not short_id:
        continue
    guid_input = qblock.select_one("input[name='guid']")
    if not guid_input:
        continue
    guid = guid_input["value"]

    body_cell = qblock.select_one("td.cell_0")
    body_html = str(body_cell) if body_cell else ""

    # Извлекаем картинки ДО удаления <script>
    img_paths = re.findall(r"ShowPictureQ\w*\('(docs/[^']+)'", body_html)
    image_urls = [f"{BASE}/{p}" for p in img_paths]

    # Извлекаем MathML (сохраняем сырое, можно потом конвертировать)
    mathml_fragments = re.findall(r"<m:math\b.*?</m:math>", body_html, re.DOTALL)

    # Текст для plain-fallback: убираем теги, заменяем картинки/формулы placeholder'ами
    text_clean = re.sub(r"<script[^>]*>.*?</script>", " [IMG] ", body_html, flags=re.DOTALL)
    text_clean = re.sub(r"<m:math\b.*?</m:math>", " [FORMULA] ", text_clean, flags=re.DOTALL)
    text_clean = BeautifulSoup(text_clean, "html.parser").get_text(" ", strip=True)

    # Варианты ответа
    is_full = "hide-form" in qblock.get("class", [])
    variants_cell = qblock.select_one("td.varinats-block")
    variants = []
    if variants_cell and not is_full:
        for row in variants_cell.select("tr.active-distractor"):
            rb = row.find("input", {"name": "answer"})
            text = row.select_one("p, td:last-child")
            if rb and text:
                variants.append({"value": rb.get("value"), "text": text.get_text(" ", strip=True)})

    # Метаданные из соседнего #iXXXXXX
    info = soup.select_one(f"div#i{short_id}")
    kes_topics = []
    answer_type = None
    if info:
        rows = info.select("tr")
        for tr in rows:
            name = tr.select_one("td.param-name")
            if not name:
                continue
            label = name.get_text(strip=True)
            value_td = tr.select("td")[-1]
            if label.startswith("КЭС"):
                kes_topics = [d.get_text(" ", strip=True) for d in value_td.select("div")]
            elif label.startswith("Тип"):
                answer_type = value_td.get_text(strip=True)

    tasks.append({
        "short_id": short_id,
        "guid": guid,
        "text_html": body_html,
        "text_plain": text_clean,
        "image_urls": image_urls,
        "mathml": mathml_fragments,
        "is_full_answer": is_full,
        "variants": variants,
        "kes_topics": kes_topics,         # list[str] — может быть несколько тем
        "answer_type": answer_type,       # "Краткий ответ" / "Выбор ответа..." / ...
    })

print(f"Parsed {len(tasks)} tasks")     # должно быть 1506
```

### Шаг 3: скачать изображения

```python
import os, pathlib

for task in tasks:
    img_dir = pathlib.Path(f"images/{task['guid']}")
    img_dir.mkdir(parents=True, exist_ok=True)
    for i, url in enumerate(task["image_urls"]):
        filename = url.rsplit("/", 1)[-1]
        out = img_dir / filename
        if out.exists():
            continue
        r = session.get(url, headers={"Referer": f"{BASE}/bank/questions.php?proj={PROJ}"}, timeout=30)
        if r.status_code == 200:
            out.write_bytes(r.content)
```

### Шаг 4: парсинг тем КЭС (с главной)

```python
index_resp = session.get(f"{BASE}/bank/index.php?proj={PROJ}", timeout=30)
index_resp.encoding = "windows-1251"
isoup = BeautifulSoup(index_resp.text, "html.parser")
themes = {}
for label in isoup.select("ul.dropdown-menu li.dropdown-item label"):
    inp = label.find("input", {"name": "theme"})
    if inp and "." in inp["value"]:        # подтемы (1.1 и т.д.)
        code = inp["value"]
        # текст после кода и пробела
        text = label.get_text(" ", strip=True)
        text = text[len(code):].strip()
        themes[code] = text
```

### Зависимости

```
requests
beautifulsoup4
lxml          # быстрый парсер для bs4
```

Опционально для MathML → LaTeX:
```
pip install xsltproc-cli       # или
pip install python-mathml2latex
```

---

## 6. Подводные камни (почему прошлый парсер сломался)

| Проблема | Причина | Решение |
|---|---|---|
| **Картинки оторваны от текста** | Картинки вставляются через `<script>document.write(...)</script>` внутри `<td class='cell_0'>`. Если убирать `<script>` ДО извлечения путей — картинки исчезают | Сначала regex `ShowPictureQ\w*\('(docs/[^']+)'` по сырому HTML cell_0, потом плейсхолдер `[IMG_N]`, потом дальнейшая чистка |
| **Формулы как кракозябры** | Charset = **windows-1251**, а внутри MathML кириллица закодирована как `&#x043C;` (HTML-entity). bs4 правильно декодирует entity, но requests без `resp.encoding="windows-1251"` даст мусор | `resp.encoding = "windows-1251"` ОБЯЗАТЕЛЬНО до `resp.text` |
| **Формулы поломаны / срезаны** | MathML использует namespace `m:` (`<m:math>...<m:mfrac>...`). Если парсер «нормализует» XML — теги могут пропасть | Использовать `html.parser` (а не `xml`), MathML фрагменты сохранять как сырой текст через regex, НЕ через bs4-сериализацию |
| **Не все 1506 заданий, только ~10** | Default `pagesize=10`. Без явного `pagesize=2000` сервер отдаст одну страницу | Всегда задавать `pagesize` |
| **Пустая страница при page=4** | Пагинация **0-индексная** (page=0 — первая). Кроме того, `pagesize=500` даёт реально page=0,1,2 (часть с большим количеством), и `page=3+` пусто | Использовать `pagesize=2000` и `page=0` — одним запросом |
| **Дублирование заданий в подсчёте** | `setQCount(1506)` совпадает с уникальными GUID. Но количество `<div class="qblock">` в HTML — 1162, потому что `qblock hide-form` (407 шт, ILI_STD_FULL) — отдельный класс. Если grep по `class="qblock"` без учёта модификатора — недосчитаешь | Селектор `div.qblock` в bs4 правильно ловит оба варианта. Для grep: `<div class="qblock( hide-form)?"` |
| **Один и тот же task GUID в разных подтемах КЭС** | В блоке `#iXXXXXX` массив КЭС-тем: одна задача может иметь 2-3 темы. Не путать с дублированием | В БД хранить N:M relation `task ↔ theme` |
| **Имя файла картинки иногда содержит ДРУГОЙ GUID** | При редактировании задания GUID картинки не пересоздаётся. Например задача GUID `1AAA01FF...` имеет картинку `xs3qstsrc2D6DB02F90...` | Привязка по DOM (картинки внутри cell_0 этой задачи), НЕ по совпадению GUID в имени файла |
| **Спецсимволы**: `&plusmn;`, `&deg;`, `&minus;`, `&nbsp;` | Множество HTML-entity в тексте | bs4 декодирует автоматически. Для regex-чистки — использовать `html.unescape()` |
| **MsoNormal классы Word** | Текст идёт из Microsoft Word, отсюда `<p class="MsoNormal">`, `<p class=MsoNormal>` (без кавычек), `<o:p>`, `<span lang=EN-US>` | Игнорировать классы, брать только `.get_text()` или сохранять весь HTML без чистки |
| **Cookies якобы нужны** | На самом деле не нужны для чтения. Сайт ставит `PHPSESSID` автоматически | Можно использовать `requests.Session()` — сама их сохранит |

---

## 7. Резюме архитектуры для парсера

```
┌─────────────────────────────────────────────────────────────┐
│  POST /bank/questions.php                                   │
│    body: search=1, pagesize=2000, page=0, proj=PROJ         │
│    accept-charset: windows-1251                             │
│    → HTML 7.5 MB со ВСЕМИ 1506 заданиями                    │
└─────────────────────────────────────────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────────────────────┐
│  Per task:                                                  │
│    div.qblock#qXXXXXX (текст + варианты)                    │
│    div#iXXXXXX        (метаданные: темы КЭС, тип ответа)    │
└─────────────────────────────────────────────────────────────┘
                  │
        ┌─────────┼──────────┬──────────────┐
        ▼         ▼          ▼              ▼
   text_html  image_urls  mathml_xml   variants[]
        │         │
        │         ▼
        │   ┌───────────────────────────────────────┐
        │   │ GET /docs/PROJ/questions/GUID/*.{ext} │
        │   │   → бинарник (gif/jpg/png)            │
        │   └───────────────────────────────────────┘
        ▼
  plain_text (с плейсхолдерами [IMG], [FORMULA])
```

**Время полного парсинга**: ~10-30 секунд на парсинг HTML + ~10-15 минут на скачивание 676 картинок (≈1-2 сек/картинку, можно параллелить, размеры от 1KB до 30KB).

**Объём данных**:
- HTML банка: 7.5 MB
- 676 картинок: ~10-30 MB суммарно
- Итого база: <50 MB

---

## 8. Артефакты разведки

| Файл | Описание |
|---|---|
| `/Users/nnn/oge 16may/research/fipi_index_raw.html` | Сырой HTML главной (фильтры + список тем КЭС) |
| `/Users/nnn/oge 16may/research/fipi_task_example.html` | HTML страницы с 10 заданиями `qkind=ILI_STD_SELECTONE` (для разработки селекторов) |
| `/Users/nnn/oge 16may/research/fipi_image_example.gif` | Пример картинки (981 B, простая GIF — схема реостата) |
| `/Users/nnn/oge 16may/research/fipi_image_example.jpg` | Пример картинки (11.7 KB, JPEG — электросхема) |
| `/Users/nnn/oge 16may/research/fipi_image_example.png` | Пример картинки (9.4 KB, PNG 623×362 — график) |
| `/Users/nnn/oge 16may/research/fipi_recon_report.md` | Этот отчёт |
