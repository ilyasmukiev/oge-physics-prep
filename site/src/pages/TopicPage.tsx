import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { getTopic, getTasksForTopic } from '../lib/corpus';
import { TaskCard } from '../components/TaskCard';
import { useProgress } from '../lib/useProgress';
import type { Difficulty, Task } from '../types';

const levelLabel: Record<Difficulty, string> = {
  easy: 'Лёгкие',
  medium: 'Средние',
  hard: 'Сложные',
};

/** Canonical OGE-2026 buckets used by the chip-filter. */
const EXAM_BUCKETS: Array<{
  key: string;
  label: string;
  short: string;
  match: (t: Task) => boolean;
}> = [
  {
    key: '1',
    label: 'Соответствие',
    short: '№1',
    match: t => t.examPart === 1 && t.examNumber === 1,
  },
  {
    key: 'short',
    label: 'Краткий ответ',
    short: '№2–15',
    match: t =>
      t.examPart === 1 &&
      (t.examNumber === 2 ||
        t.examNumberCandidates.some(n => n >= 2 && n <= 15)) &&
      t.examNumber !== 1 &&
      t.examNumber !== 16 &&
      t.examNumber !== 18,
  },
  {
    key: '16',
    label: 'Множ. выбор',
    short: '№16',
    match: t => t.examPart === 1 && t.examNumber === 16,
  },
  {
    key: '17',
    label: 'Эксперимент',
    short: '№17',
    match: t => t.examPart === 2 && t.partTwoType === 'experimental',
  },
  {
    key: '18',
    label: 'Текст · пропуски',
    short: '№18–19',
    match: t => t.examPart === 1 && (t.examNumber === 18 || t.examNumber === 19),
  },
  {
    key: '20',
    label: 'Качественная',
    short: '№20',
    match: t => t.examPart === 2 && t.partTwoType === 'qualitative',
  },
  {
    key: '21',
    label: 'Расчётная',
    short: '№21–22',
    match: t => t.examPart === 2 && t.partTwoType === 'calc',
  },
];

export function TopicPage() {
  const { id } = useParams();
  const topic = id ? getTopic(id) : undefined;
  const allTasks = useMemo(() => (topic ? getTasksForTopic(topic.id) : []), [topic]);
  const progress = useProgress();

  const [levels, setLevels] = useState<Set<Difficulty>>(new Set(['easy', 'medium', 'hard']));
  const [kesFilter, setKesFilter] = useState<string>('');
  const [videoSubIdx, setVideoSubIdx] = useState<Set<number>>(new Set());
  const [examBuckets, setExamBuckets] = useState<Set<string>>(new Set());
  const [onlyUnsolved, setOnlyUnsolved] = useState(false);

  // Reset transient filters when topic changes
  useEffect(() => {
    setKesFilter('');
    setVideoSubIdx(new Set());
    setExamBuckets(new Set());
  }, [topic?.id]);

  const availableKes = useMemo(() => {
    const set = new Set<string>();
    allTasks.forEach(t => t.subtopic && set.add(t.subtopic));
    return Array.from(set).sort((a, b) =>
      a.localeCompare(b, 'ru', { numeric: true }),
    );
  }, [allTasks]);

  /** Video-subtopic slots that actually contain at least one task. */
  const populatedVideoSubs = useMemo(() => {
    if (!topic?.videoSubtopics?.length) return [] as Array<{ idx: number; count: number }>;
    const counter = new Array(topic.videoSubtopics.length).fill(0);
    for (const t of allTasks) {
      for (const i of t.videoSubtopicIndexes) counter[i]++;
    }
    return counter
      .map((count, idx) => ({ idx, count }))
      .filter(x => x.count > 0);
  }, [allTasks, topic]);

  /** Exam-bucket chips that actually have tasks in this topic. */
  const populatedBuckets = useMemo(() => {
    return EXAM_BUCKETS.map(b => ({
      ...b,
      count: allTasks.filter(b.match).length,
    })).filter(b => b.count > 0);
  }, [allTasks]);

  const filtered = useMemo(() => {
    return allTasks.filter(t => {
      if (!levels.has(t.level)) return false;
      if (kesFilter && t.subtopic !== kesFilter) return false;
      if (videoSubIdx.size > 0) {
        const intersects = t.videoSubtopicIndexes.some(i => videoSubIdx.has(i));
        if (!intersects) return false;
      }
      if (examBuckets.size > 0) {
        const bucketHit = [...examBuckets].some(key => {
          const b = EXAM_BUCKETS.find(x => x.key === key);
          return b ? b.match(t) : false;
        });
        if (!bucketHit) return false;
      }
      if (onlyUnsolved && progress[t.id]?.status === 'solved') return false;
      return true;
    });
  }, [allTasks, levels, kesFilter, videoSubIdx, examBuckets, onlyUnsolved, progress]);

  const solvedCount = useMemo(
    () =>
      allTasks.filter(t => progress[t.id]?.status === 'solved').length,
    [allTasks, progress],
  );

  // Scroll to task if URL has a #task-XX-NN fragment
  useEffect(() => {
    const m = window.location.href.match(/#task-([\w-]+)/);
    if (!m) return;
    const id = `task-${m[1]}`;
    const tick = setTimeout(() => {
      const el = document.getElementById(id);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        el.classList.add('ring-1', 'ring-accent/60');
        setTimeout(() => el.classList.remove('ring-1', 'ring-accent/60'), 2000);
      }
    }, 250);
    return () => clearTimeout(tick);
  }, [filtered.length]);

  if (!topic) {
    return (
      <div className="text-center py-24">
        <div className="font-serif text-3xl text-ink-100 mb-2">Тема не найдена</div>
        <Link to="/" className="font-mono text-sm text-accent hover:underline">← на главную</Link>
      </div>
    );
  }

  const youtubeId = extractYouTubeId(topic.youtube);
  const pct = topic.counts.total ? (solvedCount / topic.counts.total) * 100 : 0;

  const toggleSet = <T,>(set: Set<T>, value: T): Set<T> => {
    const n = new Set(set);
    if (n.has(value)) n.delete(value);
    else n.add(value);
    return n;
  };

  const activeFilterCount =
    (kesFilter ? 1 : 0) +
    videoSubIdx.size +
    examBuckets.size +
    (onlyUnsolved ? 1 : 0) +
    (levels.size < 3 ? 1 : 0);

  return (
    <div className="space-y-10">
      {/* Header */}
      <section className="stagger">
        <Link to="/" className="font-mono text-[11px] text-ink-400 hover:text-accent transition-colors uppercase tracking-[0.18em]">
          ← Все темы
        </Link>
        <div className="mt-4 flex items-baseline gap-4">
          <span className="font-mono text-accent text-sm">{topic.num.padStart(2, '0')}</span>
          <span className="text-[10px] uppercase tracking-[0.2em] text-ink-400 font-mono">{topic.section}</span>
        </div>
        <h1 className="mt-2 font-serif text-3xl md:text-5xl font-medium leading-tight tracking-tight text-ink-100">
          {topic.title}
        </h1>

        {/* Progress strip */}
        <div className="mt-6 max-w-md">
          <div className="flex items-baseline justify-between mb-2">
            <span className="text-[11px] uppercase tracking-[0.18em] text-ink-400 font-mono">Прогресс темы</span>
            <span className="font-mono text-xs text-ink-200">{solvedCount} / {topic.counts.total} ({pct.toFixed(0)}%)</span>
          </div>
          <div className="h-1.5 bg-ink-800 rounded-full overflow-hidden">
            <div className="h-full bg-accent transition-all duration-700" style={{ width: `${pct}%` }} />
          </div>
        </div>
      </section>

      {/* Video and formulas */}
      {(youtubeId || topic.formulas.length > 0 || topic.subtopics.length > 0) && (
        <section className="grid md:grid-cols-3 gap-6">
          {youtubeId && (
            <a
              href={topic.youtube}
              target="_blank"
              rel="noreferrer"
              className="group md:col-span-1 block aspect-video rounded-xl overflow-hidden bg-ink-900 border border-ink-800/80 hover:border-accent/40 transition-colors relative"
            >
              <img
                src={`https://i.ytimg.com/vi/${youtubeId}/hqdefault.jpg`}
                alt={topic.title}
                className="w-full h-full object-cover opacity-70 group-hover:opacity-100 transition-opacity"
                loading="lazy"
              />
              <div className="absolute inset-0 flex items-end p-4 bg-gradient-to-t from-ink-950/95 to-transparent">
                <div>
                  <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-accent">Смотреть видео</div>
                  <div className="font-serif text-sm text-ink-100">Курс Владича · видео {topic.num}</div>
                </div>
              </div>
              <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-14 h-14 rounded-full bg-accent text-ink-950 flex items-center justify-center font-mono text-xl">▶</div>
            </a>
          )}
          <div className="md:col-span-2 space-y-5">
            {topic.formulas.length > 0 && (
              <div>
                <div className="text-[11px] uppercase tracking-[0.18em] text-ink-400 font-mono mb-3">
                  Ключевые формулы
                </div>
                <ul className="flex flex-wrap gap-2">
                  {topic.formulas.map(f => (
                    <li
                      key={f}
                      className="px-3 py-1.5 rounded-md bg-ink-900 border border-ink-800 font-mono text-xs text-ink-200"
                    >
                      {f}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {topic.subtopics.length > 0 && (
              <details className="group">
                <summary className="cursor-pointer text-[11px] uppercase tracking-[0.18em] text-ink-400 font-mono hover:text-accent transition-colors list-none">
                  Подтемы видео ({topic.subtopics.length}) <span className="text-ink-500 group-open:hidden">↓</span><span className="text-ink-500 hidden group-open:inline">↑</span>
                </summary>
                <ul className="mt-3 grid sm:grid-cols-2 gap-x-4 gap-y-1 text-sm text-ink-300">
                  {topic.subtopics.slice(0, 24).map(s => (
                    <li key={s} className="leading-snug pl-4 -indent-4 before:content-['·'] before:mr-2 before:text-ink-500">
                      {s}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        </section>
      )}

      {/* Filters — sticky toolbar */}
      <section className="bg-ink-950 -mx-5 md:-mx-10 lg:-mx-14 px-5 md:px-10 lg:px-14 py-4 border-y border-ink-800 space-y-3">
        {/* Row 1 — difficulty / KEC / unsolved / counter */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex gap-1.5">
            {(['easy', 'medium', 'hard'] as Difficulty[]).map(lv => (
              <button
                key={lv}
                onClick={() => {
                  setLevels(prev => {
                    const n = new Set(prev);
                    if (n.has(lv)) n.delete(lv);
                    else n.add(lv);
                    if (n.size === 0) n.add(lv);
                    return n;
                  });
                }}
                className={`px-3 py-1.5 rounded-md text-xs font-mono border transition-colors ${
                  levels.has(lv)
                    ? lv === 'easy'
                      ? 'bg-signal-easy/15 text-signal-easy border-signal-easy/40'
                      : lv === 'medium'
                        ? 'bg-signal-medium/15 text-signal-medium border-signal-medium/40'
                        : 'bg-signal-hard/15 text-signal-hard border-signal-hard/40'
                    : 'bg-ink-900 text-ink-500 border-ink-700 hover:text-ink-300'
                }`}
              >
                {levelLabel[lv]}
              </button>
            ))}
          </div>

          {availableKes.length > 1 && (
            <select
              value={kesFilter}
              onChange={e => setKesFilter(e.target.value)}
              className="px-3 py-1.5 rounded-md bg-ink-900 border border-ink-700 text-ink-200 text-xs font-mono focus:outline-none focus:border-accent"
            >
              <option value="">Все КЭС ({availableKes.length})</option>
              {availableKes.map(s => (
                <option key={s} value={s}>КЭС {s}</option>
              ))}
            </select>
          )}

          <label className="flex items-center gap-2 text-xs font-mono text-ink-300 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={onlyUnsolved}
              onChange={e => setOnlyUnsolved(e.target.checked)}
              className="accent-accent w-3.5 h-3.5"
            />
            Только нерешённые
          </label>

          {activeFilterCount > 0 && (
            <button
              onClick={() => {
                setLevels(new Set(['easy', 'medium', 'hard']));
                setKesFilter('');
                setVideoSubIdx(new Set());
                setExamBuckets(new Set());
                setOnlyUnsolved(false);
              }}
              className="text-[11px] font-mono text-ink-400 hover:text-accent transition-colors underline-offset-2 hover:underline"
            >
              Сбросить ({activeFilterCount})
            </button>
          )}

          <div className="ml-auto font-mono text-[11px] text-ink-400">
            {filtered.length} <span className="text-ink-500">/ {allTasks.length}</span>
          </div>
        </div>

        {/* Row 2 — OGE exam-number chips */}
        {populatedBuckets.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[10px] uppercase tracking-[0.2em] text-ink-500 font-mono pr-1 shrink-0">
              Номер ОГЭ
            </span>
            {populatedBuckets.map(b => {
              const active = examBuckets.has(b.key);
              return (
                <button
                  key={b.key}
                  onClick={() => setExamBuckets(prev => toggleSet(prev, b.key))}
                  title={b.label}
                  className={`group inline-flex items-baseline gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-mono border transition-all ${
                    active
                      ? 'bg-accent/15 text-accent border-accent/50'
                      : 'bg-ink-900 text-ink-400 border-ink-800 hover:border-ink-600 hover:text-ink-200'
                  }`}
                >
                  <span className={`font-semibold ${active ? '' : 'text-ink-300 group-hover:text-ink-100'}`}>{b.short}</span>
                  <span className="opacity-70 text-[10px]">·</span>
                  <span className="opacity-90">{b.label}</span>
                  <span className={`ml-1 px-1 rounded text-[9px] tabular-nums ${active ? 'bg-accent/20 text-accent' : 'bg-ink-800/80 text-ink-500'}`}>
                    {b.count}
                  </span>
                </button>
              );
            })}
          </div>
        )}

        {/* Row 3 — Video subtopic chips */}
        {populatedVideoSubs.length > 0 && topic.videoSubtopics.length > 0 && (
          <div className="flex flex-wrap items-start gap-2">
            <span className="text-[10px] uppercase tracking-[0.2em] text-ink-500 font-mono pr-1 pt-1 shrink-0">
              Подтема видео
            </span>
            {populatedVideoSubs.map(({ idx, count }) => {
              const sub = topic.videoSubtopics[idx];
              const active = videoSubIdx.has(idx);
              return (
                <button
                  key={idx}
                  onClick={() => setVideoSubIdx(prev => toggleSet(prev, idx))}
                  title={`${sub.title}\n${sub.approx_time}`}
                  className={`max-w-[22rem] text-left px-2.5 py-1 rounded-md text-[11px] border transition-all leading-snug ${
                    active
                      ? 'bg-accent/12 text-ink-100 border-accent/50'
                      : 'bg-ink-900 text-ink-400 border-ink-800 hover:border-ink-600 hover:text-ink-200'
                  }`}
                >
                  <span className={`font-serif ${active ? 'text-accent' : ''}`}>
                    {truncate(sub.title, 56)}
                  </span>
                  <span className={`ml-1.5 font-mono text-[9px] tabular-nums ${active ? 'text-accent/70' : 'text-ink-500'}`}>
                    {count}
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {/* Tasks */}
      <section className="space-y-5">
        {filtered.length === 0 ? (
          <div className="text-center py-24 text-ink-400 font-mono text-sm">
            Под фильтры ничего не подошло
          </div>
        ) : (
          filtered.map((t, i) => <TaskCard key={t.id} task={t} index={i + 1} />)
        )}
      </section>
    </div>
  );
}

function extractYouTubeId(url: string): string | null {
  if (!url) return null;
  const m = url.match(/(?:v=|youtu\.be\/|embed\/)([\w-]{11})/);
  return m ? m[1] : null;
}

function truncate(s: string, max: number): string {
  if (s.length <= max) return s;
  return s.slice(0, max - 1).replace(/\s+\S*$/, '') + '…';
}
