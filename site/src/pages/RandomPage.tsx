import { useEffect, useMemo, useRef, useState } from 'react';
import { tasks } from '../lib/corpus';
import { TaskCard } from '../components/TaskCard';
import type { Task } from '../types';

const TASK_COUNT = 25;
const DURATION_SEC = 180 * 60;

/**
 * Canonical OGE-2026 slot map. Each entry produces ONE numbered task in the variant.
 * The order is the order tasks appear in a real ОГЭ paper.
 */
type Slot = {
  /** Position in the final variant (1..25). */
  pos: number;
  /** Display label, e.g. "№1" or "№18". */
  label: string;
  /** Part 1 or Part 2. */
  part: 1 | 2;
  /** Predicate the task must satisfy. */
  pick: (t: Task, taken: Set<string>) => boolean;
  /** Optional max-points hint shown in the UI. */
  points?: number;
};

const SLOTS: Slot[] = [
  // Position 1 — Установление соответствия
  {
    pos: 1,
    label: '№1',
    part: 1,
    points: 2,
    pick: (t, taken) => !taken.has(t.id) && t.examPart === 1 && t.examNumber === 1,
  },
  // Positions 2..15 — Short answers (numbers, single choice). Mix topics for variety.
  ...range(2, 15).map((pos): Slot => ({
    pos,
    label: `№${pos}`,
    part: 1,
    points: 1,
    pick: (t, taken) =>
      !taken.has(t.id) &&
      t.examPart === 1 &&
      t.examNumber !== 1 &&
      t.examNumber !== 16 &&
      t.examNumber !== 18 &&
      t.examNumber !== 19,
  })),
  // Position 16 — multiple-choice (выбрать ДВА)
  {
    pos: 16,
    label: '№16',
    part: 1,
    points: 2,
    pick: (t, taken) => !taken.has(t.id) && t.examPart === 1 && t.examNumber === 16,
  },
  // Position 17 — Эксперимент (Part 2)
  {
    pos: 17,
    label: '№17',
    part: 2,
    points: 3,
    pick: (t, taken) =>
      !taken.has(t.id) && t.examPart === 2 && t.partTwoType === 'experimental',
  },
  // Positions 18 & 19 — текст с пропусками
  {
    pos: 18,
    label: '№18',
    part: 2,
    points: 2,
    pick: (t, taken) =>
      !taken.has(t.id) &&
      t.examPart === 1 &&
      (t.examNumber === 18 || t.examNumber === 19),
  },
  {
    pos: 19,
    label: '№19',
    part: 2,
    points: 2,
    pick: (t, taken) =>
      !taken.has(t.id) &&
      t.examPart === 1 &&
      (t.examNumber === 18 || t.examNumber === 19),
  },
  // Position 20 — Качественная (Part 2)
  {
    pos: 20,
    label: '№20',
    part: 2,
    points: 3,
    pick: (t, taken) =>
      !taken.has(t.id) && t.examPart === 2 && t.partTwoType === 'qualitative',
  },
  // Positions 21 & 22 — Расчётные (Part 2)
  {
    pos: 21,
    label: '№21',
    part: 2,
    points: 3,
    pick: (t, taken) =>
      !taken.has(t.id) && t.examPart === 2 && t.partTwoType === 'calc',
  },
  {
    pos: 22,
    label: '№22',
    part: 2,
    points: 3,
    pick: (t, taken) =>
      !taken.has(t.id) && t.examPart === 2 && t.partTwoType === 'calc',
  },
];

function range(from: number, to: number): number[] {
  const out: number[] = [];
  for (let i = from; i <= to; i++) out.push(i);
  return out;
}

function pickRandom<T>(arr: T[]): T | undefined {
  if (!arr.length) return undefined;
  return arr[Math.floor(Math.random() * arr.length)];
}

interface VariantItem {
  slot: Slot;
  task: Task | null;
}

/**
 * Build a canonical 25-position OGE variant.
 * Each position is filled with one randomly-chosen task satisfying the slot predicate.
 * For short-answer slots (№2-15) we additionally try to maximise topic diversity.
 */
function buildVariant(): VariantItem[] {
  const taken = new Set<string>();
  const items: VariantItem[] = [];

  // First pass: rare slots (1, 16, 17, 18, 19, 20, 21, 22)
  const rareKeys = new Set([1, 16, 17, 18, 19, 20, 21, 22]);
  const order = [
    ...SLOTS.filter(s => rareKeys.has(s.pos)),
    ...SLOTS.filter(s => !rareKeys.has(s.pos)),
  ];

  // Track topics already used in short-answer slots to encourage variety
  const shortAnswerTopics = new Set<string>();

  for (const slot of order) {
    let pool = tasks.filter(t => slot.pick(t, taken));

    if (slot.pos >= 2 && slot.pos <= 15) {
      // Prefer topics not yet used in this section
      const fresh = pool.filter(t => !shortAnswerTopics.has(t.topicNum));
      if (fresh.length) pool = fresh;
    }

    const picked = pickRandom(pool) ?? null;
    if (picked) {
      taken.add(picked.id);
      if (slot.pos >= 2 && slot.pos <= 15) shortAnswerTopics.add(picked.topicNum);
    }
    items.push({ slot, task: picked });
  }

  // Sort back to position order
  items.sort((a, b) => a.slot.pos - b.slot.pos);
  return items;
}

function fmtTime(s: number): string {
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = s % 60;
  if (h > 0) {
    return `${h}:${m.toString().padStart(2, '0')}:${ss.toString().padStart(2, '0')}`;
  }
  return `${m}:${ss.toString().padStart(2, '0')}`;
}

const PART_TWO_LABEL: Record<string, string> = {
  experimental: 'эксперимент',
  qualitative: 'качественная',
  calc: 'расчётная',
};

export function RandomPage() {
  const [variant, setVariant] = useState<VariantItem[] | null>(null);
  const [seed, setSeed] = useState(0);
  const [showAnswers, setShowAnswers] = useState(false);
  const [seconds, setSeconds] = useState(DURATION_SEC);
  const tickRef = useRef<number | null>(null);

  useEffect(() => {
    if (!variant || showAnswers) {
      if (tickRef.current) clearInterval(tickRef.current);
      return;
    }
    tickRef.current = window.setInterval(() => {
      setSeconds(s => Math.max(0, s - 1));
    }, 1000);
    return () => {
      if (tickRef.current) clearInterval(tickRef.current);
    };
  }, [variant, showAnswers]);

  useEffect(() => {
    if (variant && seconds === 0 && !showAnswers) setShowAnswers(true);
  }, [seconds, variant, showAnswers]);

  const start = () => {
    setVariant(buildVariant());
    setSeed(s => s + 1);
    setShowAnswers(false);
    setSeconds(DURATION_SEC);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const reset = () => {
    setVariant(null);
    setShowAnswers(false);
    setSeconds(DURATION_SEC);
  };

  const stats = useMemo(() => {
    if (!variant) return null;
    const present = variant.filter(v => v.task !== null);
    const missing = variant.filter(v => v.task === null).map(v => v.slot.label);
    const totalPoints = variant.reduce((acc, v) => acc + (v.slot.points ?? 0), 0);
    const part1 = present.filter(v => v.slot.part === 1).length;
    const part2 = present.filter(v => v.slot.part === 2).length;
    return { present: present.length, missing, totalPoints, part1, part2 };
  }, [variant]);

  // ─── Empty state — intro / generate ──────────────────────────────────────
  if (!variant) {
    return (
      <div className="max-w-3xl mx-auto py-12 stagger">
        <div className="text-[11px] uppercase tracking-[0.22em] text-accent font-mono mb-4">
          Симуляция экзамена · ОГЭ-2026
        </div>
        <h1 className="font-serif text-4xl md:text-6xl font-medium leading-[0.98] tracking-tightest text-ink-100">
          Пробник. <br />
          <span className="text-ink-400 italic font-light">25 заданий, </span>
          <span className="text-accent">180 минут</span>.
        </h1>
        <p className="mt-6 text-lg text-ink-300 font-serif leading-relaxed">
          Структура соответствует реальному КИМу ФИПИ: №1 — установление соответствия, №2–15 — короткий ответ из разных тем,
          №16 — множественный выбор, дальше — вторая часть с развёрнутым ответом: эксперимент, текст с пропусками,
          качественная и две расчётные задачи.
        </p>

        {/* Structure table */}
        <div className="mt-10 border border-ink-800 rounded-xl overflow-hidden">
          <div className="grid grid-cols-12 text-[10px] uppercase tracking-[0.2em] text-ink-500 font-mono bg-ink-900/60 border-b border-ink-800">
            <div className="col-span-3 px-4 py-3">Позиция</div>
            <div className="col-span-7 px-4 py-3">Тип задания</div>
            <div className="col-span-2 px-4 py-3 text-right">Баллы</div>
          </div>
          {[
            { rng: '№1', type: 'Установление соответствия', pts: '2' },
            { rng: '№2–15', type: 'Краткий ответ (число / выбор одного)', pts: '14' },
            { rng: '№16', type: 'Множественный выбор', pts: '2' },
            { rng: '№17', type: 'Экспериментальная задача', pts: '3' },
            { rng: '№18–19', type: 'Текст с пропусками', pts: '4' },
            { rng: '№20', type: 'Качественная задача', pts: '3' },
            { rng: '№21–22', type: 'Расчётные задачи', pts: '6' },
          ].map((row, i, arr) => (
            <div
              key={row.rng}
              className={`grid grid-cols-12 text-sm ${i < arr.length - 1 ? 'border-b border-ink-800/70' : ''}`}
            >
              <div className="col-span-3 px-4 py-3 font-mono text-accent">{row.rng}</div>
              <div className="col-span-7 px-4 py-3 font-serif text-ink-200">{row.type}</div>
              <div className="col-span-2 px-4 py-3 font-mono text-ink-300 text-right tabular-nums">{row.pts}</div>
            </div>
          ))}
          <div className="grid grid-cols-12 text-sm bg-ink-900/40 border-t border-ink-800">
            <div className="col-span-10 px-4 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-ink-400">
              Максимум за вариант
            </div>
            <div className="col-span-2 px-4 py-3 font-mono text-accent text-right tabular-nums">34</div>
          </div>
        </div>

        <button
          onClick={start}
          className="mt-10 w-full py-4 rounded-md bg-accent text-ink-950 font-semibold hover:bg-accent/90 transition-colors text-base"
        >
          Сгенерировать вариант №{seed + 1}
        </button>
        <div className="mt-3 text-[11px] font-mono text-ink-500 text-center">
          Случайная выборка из корпуса · {tasks.length} задач доступно
        </div>
      </div>
    );
  }

  // ─── Active variant ──────────────────────────────────────────────────────
  const part1Items = variant.filter(v => v.slot.part === 1 || v.slot.pos === 18 || v.slot.pos === 19);
  const part2Items = variant.filter(v => v.slot.part === 2 && v.slot.pos !== 18 && v.slot.pos !== 19);
  // Section grouping: positions 1-16 in Part I, 17-22 in Part II
  const partI = variant.filter(v => v.slot.pos <= 16);
  const partII = variant.filter(v => v.slot.pos >= 17);

  return (
    <div className="space-y-10">
      {/* Sticky timer */}
      <div className="sticky top-[57px] z-10 -mx-5 md:-mx-10 lg:-mx-14 px-5 md:px-10 lg:px-14 py-3 bg-ink-950/95 backdrop-blur border-b border-ink-800/60">
        <div className="flex items-center gap-4 flex-wrap">
          <div
            className={`font-mono text-2xl md:text-3xl tabular-nums leading-none ${
              seconds < 600 && !showAnswers ? 'text-signal-hard animate-pulse-soft' : 'text-ink-100'
            }`}
          >
            {showAnswers ? '— Завершено —' : fmtTime(seconds)}
          </div>
          <div className="flex flex-col">
            <span className="font-mono text-[10px] text-ink-500 uppercase tracking-[0.2em]">
              Вариант · {variant.length} заданий
            </span>
            {stats && (
              <span className="font-mono text-[11px] text-ink-300">
                {stats.part1} ч.1 · {stats.part2} ч.2
                {stats.missing.length > 0 && (
                  <span className="text-signal-hard ml-2">
                    нет данных: {stats.missing.join(', ')}
                  </span>
                )}
              </span>
            )}
          </div>
          <div className="ml-auto flex gap-2">
            {!showAnswers && (
              <button
                onClick={() => setShowAnswers(true)}
                className="px-3 py-1.5 rounded-md bg-accent text-ink-950 text-xs font-mono font-semibold hover:bg-accent/90 transition-colors"
              >
                Показать ответы
              </button>
            )}
            <button
              onClick={reset}
              className="px-3 py-1.5 rounded-md border border-ink-700 text-ink-300 text-xs font-mono hover:border-accent hover:text-accent transition-colors"
            >
              {showAnswers ? 'Новый вариант' : 'Сбросить'}
            </button>
          </div>
        </div>
      </div>

      {/* PART I */}
      <PartDivider
        numeral="I"
        title="Часть первая"
        subtitle="Задания с кратким ответом · №1–16"
        accent={false}
      />
      <div className="space-y-5">
        {partI.map(item => (
          <VariantSlot
            key={`${seed}-${item.slot.pos}`}
            item={item}
            total={variant.length}
            hideAnswers={!showAnswers}
          />
        ))}
      </div>

      {/* PART II */}
      <PartDivider
        numeral="II"
        title="Часть вторая"
        subtitle="Задания с развёрнутым ответом · №17–22"
        accent
      />
      <div className="space-y-5">
        {partII.map(item => (
          <VariantSlot
            key={`${seed}-${item.slot.pos}`}
            item={item}
            total={variant.length}
            hideAnswers={!showAnswers}
          />
        ))}
      </div>

      {showAnswers && (
        <div className="text-center py-8 font-mono text-sm text-ink-400">
          Готово. Сверь ответы выше — отметь решённые/нерешённые задачи.
        </div>
      )}
    </div>
  );
}

// ─── Part divider ────────────────────────────────────────────────────────────

function PartDivider({
  numeral,
  title,
  subtitle,
  accent,
}: {
  numeral: string;
  title: string;
  subtitle: string;
  accent: boolean;
}) {
  return (
    <section className="relative pt-4">
      <div className="flex items-center gap-5 mb-2">
        <div
          className={`font-serif italic font-light leading-none select-none ${
            accent ? 'text-accent/80' : 'text-ink-700'
          }`}
          style={{ fontSize: 'clamp(3.2rem, 7vw, 5.6rem)' }}
        >
          {numeral}
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-[0.24em] text-ink-500 font-mono">
            {subtitle}
          </div>
          <div className="font-serif text-2xl md:text-3xl text-ink-100 mt-1 tracking-tight">
            {title}
          </div>
        </div>
        <div className="flex-1 h-px editorial-rule ml-2" />
      </div>
    </section>
  );
}

// ─── Variant slot ────────────────────────────────────────────────────────────

function VariantSlot({
  item,
  total,
  hideAnswers,
}: {
  item: VariantItem;
  total: number;
  hideAnswers: boolean;
}) {
  const { slot, task } = item;

  if (!task) {
    return (
      <article className="border border-dashed border-signal-hard/40 rounded-xl px-6 py-8 bg-signal-hard/[0.04]">
        <header className="flex items-center gap-3 mb-2">
          <span className="font-mono text-xs text-signal-hard">
            Задание {slot.label} / {total}
          </span>
          <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-ink-500">
            нет подходящей задачи в корпусе
          </span>
        </header>
        <p className="font-serif text-ink-300 text-sm">
          В банке не нашлось задачи, отвечающей этому слоту. Сгенерируй новый вариант.
        </p>
      </article>
    );
  }

  const partLabel = slot.part === 2 && task.partTwoType ? PART_TWO_LABEL[task.partTwoType] : '';

  return (
    <div className="relative">
      <SlotHeader slot={slot} total={total} partLabel={partLabel} />
      <TaskCard task={task} index={undefined} hideAnswers={hideAnswers} />
    </div>
  );
}

function SlotHeader({
  slot,
  total,
  partLabel,
}: {
  slot: Slot;
  total: number;
  partLabel: string;
}) {
  return (
    <div className="flex items-baseline gap-3 mb-2 px-1">
      <span className="font-mono text-[11px] uppercase tracking-[0.2em] text-accent">
        Задание {slot.label}
      </span>
      <span className="font-mono text-[10px] text-ink-500 tabular-nums">
        / {total}
      </span>
      {partLabel && (
        <span className="font-mono text-[10px] text-ink-400 italic">
          · {partLabel}
        </span>
      )}
      <span className="ml-auto font-mono text-[10px] text-ink-500">
        {slot.points ? `до ${slot.points} б.` : ''}
      </span>
    </div>
  );
}
