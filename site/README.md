# ОГЭ Физика · Локальный сайт подготовки

Локальный статический сайт для 9-классника, готовящегося к ОГЭ по физике.
Корпус — 1489+ задач ФИПИ из `../topics/`, разложенных по 8 темам видеокурса Владича 2025.

## Запуск (dev)

```bash
cd site
npm install        # один раз
npm run dev        # парсит корпус и стартует Vite на http://127.0.0.1:4321
```

Открыть в браузере: <http://127.0.0.1:4321/>

## Сборка статики

```bash
npm run build      # пересобирает контент → dist/
npm run preview    # локальный preview сборки
```

После `npm run build` всё лежит в `dist/`. Открыть `dist/index.html` —
работает без сервера (используется hash-роутинг + относительные пути).

## Обновление корпуса

После любого изменения в `../topics/NN_*/{README.md,tasks.md}` или `images/`
просто перезапусти:

```bash
npm run dev        # автоматически запускает build:content
# или вручную
npm run build:content
```

`scripts/build-content.ts` пройдёт по всем темам, распарсит задачи и пересоберёт
`src/data/content.json` + перекинет картинки в `public/topic-images/NN/`.

## Что есть

- **Главная** (`#/`) — обзор тем, общий прогресс, мини-статистика
- **Тема** (`#/topics/<id>`) — все задачи темы с фильтрами:
  - Чипы сложности (мульти): Лёгкие · Средние · Сложные
  - Селектор подтемы (КЭС)
  - Тоггл "только нерешённые"
  - YouTube-видео темы + ключевые формулы
- **Пробник** (`#/random`) — 25 случайных задач, таймер на 180 мин,
  два режима: «как реальный ОГЭ» и «равномерно по 8 темам»
- **Поиск** (Cmd/Ctrl + K) — Fuse.js по условиям и решениям всех задач
- **Прогресс** — отметки "✓ Решил" / "✗ Не получилось", хранятся в localStorage

## Стек

- Vite + React 19 + TypeScript (strict)
- Tailwind CSS 3 (kастомная dark-палитра + JetBrains Mono / Source Serif 4)
- KaTeX (рендеринг `$...$` и `$$...$$` в условиях/решениях)
- Fuse.js (нечёткий полнотекстовый поиск)
- react-router-dom v7 (HashRouter — для запуска без сервера)

## Ключевые файлы

- `scripts/build-content.ts` — парсер `tasks.md` и `README.md`
- `src/data/content.json` — собранный корпус (генерируемый)
- `src/components/TaskCard.tsx` — карточка задачи с math + lightbox + статусом
- `src/components/SearchModal.tsx` — Cmd-K поиск
- `src/pages/TopicPage.tsx` — страница темы с фильтрами
- `src/pages/RandomPage.tsx` — генератор пробника + таймер
- `src/lib/progress.ts` — localStorage helper
- `src/lib/math.ts` — мини-markdown с KaTeX
