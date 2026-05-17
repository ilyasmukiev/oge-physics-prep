import { Link } from 'react-router-dom';
import { topics, tasks } from '../lib/corpus';
import { useProgress } from '../lib/useProgress';
import { clearAll } from '../lib/progress';

function shortTitle(s: string): string {
  return s.split(/[—\-,(]/)[0].trim();
}

export function HomePage() {
  const progress = useProgress();
  const total = tasks.length;
  const solved = Object.values(progress).filter(p => p.status === 'solved').length;
  const failed = Object.values(progress).filter(p => p.status === 'failed').length;
  const pct = total ? (solved / total) * 100 : 0;

  return (
    <div className="space-y-14">
      {/* Hero */}
      <section className="stagger">
        <div className="text-[11px] uppercase tracking-[0.22em] text-accent font-mono mb-4">
          ОГЭ · 9 класс · физика
        </div>
        <h1 className="font-serif text-5xl md:text-6xl lg:text-7xl font-medium leading-[0.96] tracking-tightest text-ink-100">
          Готовься к экзамену <br />
          <span className="text-ink-400 italic font-light">на корпусе из</span> <span className="text-accent">{total.toLocaleString('ru-RU')} задач</span>.
        </h1>
        <p className="mt-6 max-w-2xl text-lg text-ink-300 font-serif leading-relaxed">
          Восемь тем, разложенных по сложности и подтемам КЭС ФИПИ. Лёгкие, средние и сложные задания, разбор и формулы — всё локально, без интернета.
        </p>

        <div className="mt-8 flex flex-wrap gap-3">
          <Link
            to="/random"
            className="inline-flex items-center gap-2 px-5 py-3 rounded-md bg-accent text-ink-950 font-semibold hover:bg-accent/90 transition-colors text-sm"
          >
            Собрать пробник ОГЭ
            <span className="font-mono text-xs opacity-70">→</span>
          </Link>
          <Link
            to={`/topics/${topics[0].id}`}
            className="inline-flex items-center gap-2 px-5 py-3 rounded-md border border-ink-700 text-ink-200 hover:border-accent hover:text-accent transition-colors text-sm font-mono"
          >
            Начать с темы 01
          </Link>
        </div>
      </section>

      <hr className="border-0 h-px editorial-rule" />

      {/* Progress summary */}
      <section className="grid grid-cols-2 md:grid-cols-4 gap-5">
        <Stat label="Всего задач" value={total} mono />
        <Stat label="Решено" value={solved} accent />
        <Stat label="Не получилось" value={failed} signalHard />
        <Stat label="Прогресс" value={`${pct.toFixed(1)}%`} />
      </section>

      <section>
        <div className="flex items-baseline justify-between mb-3">
          <span className="text-[11px] uppercase tracking-[0.18em] text-ink-400 font-mono">Общий путь</span>
          <span className="font-mono text-xs text-ink-300">{solved} / {total}</span>
        </div>
        <div className="h-2 bg-ink-800 rounded-full overflow-hidden">
          <div
            className="h-full bg-accent transition-all duration-1000 ease-out"
            style={{ width: `${pct}%` }}
          />
        </div>
        {(solved + failed > 0) && (
          <button
            onClick={() => { if (confirm('Сбросить весь прогресс?')) clearAll(); }}
            className="mt-3 text-[11px] font-mono text-ink-500 hover:text-signal-hard transition-colors"
          >
            сбросить прогресс
          </button>
        )}
      </section>

      <hr className="border-0 h-px editorial-rule" />

      {/* Topics grid */}
      <section>
        <div className="flex items-baseline justify-between mb-6">
          <h2 className="font-serif text-2xl text-ink-100">Темы курса</h2>
          <span className="text-[11px] uppercase tracking-[0.18em] text-ink-400 font-mono">
            {topics.length} тем · по видео Владича
          </span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 stagger">
          {topics.map(t => {
            const topicEntries = Object.entries(progress).filter(([id]) =>
              id.startsWith(`${t.num}-`),
            );
            const topicSolved = topicEntries.filter(([, r]) => r.status === 'solved').length;
            const topicPct = t.counts.total ? (topicSolved / t.counts.total) * 100 : 0;

            return (
              <Link
                key={t.id}
                to={`/topics/${t.id}`}
                className="group block p-6 rounded-xl bg-ink-900/60 border border-ink-800/80 hover:border-accent/40 transition-colors"
              >
                <div className="flex items-baseline justify-between gap-3 mb-3">
                  <span className="font-mono text-[11px] text-accent">
                    {t.num.padStart(2, '0')}
                  </span>
                  <span className="font-mono text-[10px] text-ink-500 uppercase tracking-wider">
                    {t.section || 'Раздел'}
                  </span>
                </div>
                <h3 className="font-serif text-xl text-ink-100 leading-snug mb-3 group-hover:text-accent transition-colors">
                  {shortTitle(t.title)}
                </h3>
                <div className="flex items-baseline gap-3 mb-3 text-[11px] font-mono">
                  <span className="text-signal-easy">{t.counts.easy} лёг</span>
                  <span className="text-signal-medium">{t.counts.medium} сред</span>
                  <span className="text-signal-hard">{t.counts.hard} слож</span>
                  <span className="text-ink-400 ml-auto">{t.counts.total} всего</span>
                </div>
                <div className="h-[3px] bg-ink-800 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-accent transition-all duration-700"
                    style={{ width: `${topicPct}%` }}
                  />
                </div>
                <div className="mt-2 font-mono text-[10px] text-ink-400">
                  {topicSolved} решено · {topicPct.toFixed(0)}%
                </div>
              </Link>
            );
          })}
        </div>
      </section>
    </div>
  );
}

function Stat({
  label,
  value,
  accent,
  signalHard,
  mono,
}: {
  label: string;
  value: number | string;
  accent?: boolean;
  signalHard?: boolean;
  mono?: boolean;
}) {
  const color = accent ? 'text-accent' : signalHard ? 'text-signal-hard' : 'text-ink-100';
  return (
    <div className="border-t border-ink-800/80 pt-3">
      <div className="text-[10px] uppercase tracking-[0.2em] text-ink-400 font-mono mb-2">
        {label}
      </div>
      <div className={`${color} ${mono ? 'font-mono' : 'font-serif'} text-3xl md:text-4xl font-medium tracking-tight tabular-nums`}>
        {value}
      </div>
    </div>
  );
}
