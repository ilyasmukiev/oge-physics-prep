import { useState } from 'react';
import type { Task } from '../types';
import { renderMd } from '../lib/math';
import { setStatus } from '../lib/progress';
import { useProgress } from '../lib/useProgress';

const levelMeta: Record<Task['level'], { label: string; chip: string; bar: string }> = {
  easy: {
    label: 'Лёгкая',
    chip: 'bg-signal-easy/15 text-signal-easy border-signal-easy/30',
    bar: 'bg-signal-easy',
  },
  medium: {
    label: 'Средняя',
    chip: 'bg-signal-medium/15 text-signal-medium border-signal-medium/30',
    bar: 'bg-signal-medium',
  },
  hard: {
    label: 'Сложная',
    chip: 'bg-signal-hard/15 text-signal-hard border-signal-hard/30',
    bar: 'bg-signal-hard',
  },
};

export function TaskCard({
  task,
  index,
  hideAnswers = false,
}: {
  task: Task;
  index?: number;
  hideAnswers?: boolean;
}) {
  const [showSolution, setShowSolution] = useState(false);
  const [lightbox, setLightbox] = useState(false);
  const progress = useProgress();
  const status = progress[task.id]?.status ?? null;
  const meta = levelMeta[task.level];

  return (
    <article
      id={`task-${task.id}`}
      className="group relative bg-ink-900/70 border border-ink-800/80 rounded-xl overflow-hidden transition-colors hover:border-ink-700"
    >
      {/* Status bar */}
      <div className={`absolute left-0 top-0 bottom-0 w-[3px] transition-colors ${status === 'solved' ? 'bg-accent' : status === 'failed' ? 'bg-signal-hard' : meta.bar + ' opacity-0 group-hover:opacity-40'}`} />

      <div className="p-6 md:p-8">
        <header className="flex flex-wrap items-baseline gap-3 mb-5">
          <span className="font-mono text-[11px] text-ink-400">
            № <span className="text-ink-200">{index ?? task.num}</span>
          </span>
          <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono uppercase tracking-wider border ${meta.chip}`}>
            {meta.label}
          </span>
          {task.subtopic && (
            <span className="px-2 py-0.5 rounded-full text-[10px] font-mono text-ink-300 bg-ink-800/60 border border-ink-700/60">
              КЭС {task.subtopic}
            </span>
          )}
          <span className="font-mono text-[10px] text-ink-500 ml-auto">
            {task.id}
          </span>
        </header>

        {task.image && (
          <button
            type="button"
            onClick={() => setLightbox(true)}
            className="block mb-5 mx-auto relative group/img"
            aria-label="Увеличить картинку"
          >
            <div className="rounded-2xl border border-ink-700/70 bg-white/95 p-3 overflow-hidden transition-transform group-hover/img:scale-[1.01]">
              <img
                src={task.image}
                alt=""
                className="block max-h-72 mx-auto"
                loading="lazy"
              />
            </div>
            <span className="absolute top-2 right-2 px-1.5 py-0.5 text-[10px] font-mono bg-ink-950/80 text-ink-300 rounded">
              ↗ увеличить
            </span>
          </button>
        )}

        <div className="md-body text-ink-100 font-serif" dangerouslySetInnerHTML={{ __html: renderMd(task.text) }} />

        {task.options.length > 0 && (
          <ol className="mt-5 space-y-1.5 text-ink-200 font-mono text-sm">
            {task.options.map(opt => (
              <li key={opt} className="pl-4 -indent-4 leading-relaxed" dangerouslySetInnerHTML={{ __html: renderMd(opt) }} />
            ))}
          </ol>
        )}

        {!hideAnswers && task.solution && (
          <div className="mt-6 pt-5 border-t border-ink-800/70">
            <button
              onClick={() => setShowSolution(s => !s)}
              className="text-sm font-mono text-accent hover:text-accent/80 transition-colors flex items-center gap-2"
            >
              <span className="inline-block transition-transform" style={{ transform: showSolution ? 'rotate(90deg)' : 'none' }}>›</span>
              {showSolution ? 'Скрыть решение' : 'Показать решение'}
            </button>
            {showSolution && (
              <div className="mt-4 space-y-4 animate-fade-up">
                {task.solution.approach && (
                  <SolutionBlock label="Подход" body={task.solution.approach} />
                )}
                {task.solution.steps && (
                  <SolutionBlock label="Решение" body={task.solution.steps} />
                )}
                {task.solution.answer && (
                  <div className="px-4 py-3 rounded-lg bg-accent/10 border border-accent/30">
                    <div className="text-[10px] uppercase tracking-[0.2em] text-accent/80 font-mono mb-1">Ответ</div>
                    <div className="md-body text-ink-100 font-serif text-base" dangerouslySetInnerHTML={{ __html: renderMd(task.solution.answer) }} />
                  </div>
                )}
                {task.solution.hint && (
                  <SolutionBlock label="Подсказка по теме" body={task.solution.hint} muted />
                )}
              </div>
            )}
          </div>
        )}

        <div className="mt-6 pt-4 border-t border-ink-800/70 flex flex-wrap gap-2 items-center">
          <button
            onClick={() => setStatus(task.id, status === 'solved' ? null : 'solved')}
            className={`text-xs font-mono px-3 py-1.5 rounded-md border transition-colors ${
              status === 'solved'
                ? 'bg-accent text-ink-950 border-accent'
                : 'bg-transparent text-ink-300 border-ink-700 hover:border-accent hover:text-accent'
            }`}
          >
            {status === 'solved' ? '✓ Решено' : '✓ Я решил'}
          </button>
          <button
            onClick={() => setStatus(task.id, status === 'failed' ? null : 'failed')}
            className={`text-xs font-mono px-3 py-1.5 rounded-md border transition-colors ${
              status === 'failed'
                ? 'bg-signal-hard/20 text-signal-hard border-signal-hard/50'
                : 'bg-transparent text-ink-400 border-ink-700 hover:border-signal-hard/60 hover:text-signal-hard'
            }`}
          >
            {status === 'failed' ? '✗ Не получилось' : '✗ Не получилось'}
          </button>
          {status && (
            <button
              onClick={() => setStatus(task.id, null)}
              className="text-[11px] font-mono text-ink-500 hover:text-ink-300 transition-colors ml-1"
            >
              сбросить
            </button>
          )}
        </div>
      </div>

      {lightbox && task.image && (
        <div
          onClick={() => setLightbox(false)}
          className="fixed inset-0 z-50 bg-ink-950/95 backdrop-blur p-6 md:p-12 flex items-center justify-center animate-fade-in cursor-zoom-out"
        >
          <div className="bg-white rounded-2xl p-6 max-w-[92vw] max-h-[92vh] overflow-auto">
            <img src={task.image} alt="" className="max-w-full" />
          </div>
        </div>
      )}
    </article>
  );
}

function SolutionBlock({ label, body, muted = false }: { label: string; body: string; muted?: boolean }) {
  return (
    <div className={muted ? 'opacity-80' : ''}>
      <div className="text-[10px] uppercase tracking-[0.2em] text-ink-400 font-mono mb-1.5">{label}</div>
      <div className={`md-body font-serif ${muted ? 'text-ink-300 text-sm' : 'text-ink-100'}`} dangerouslySetInnerHTML={{ __html: renderMd(body) }} />
    </div>
  );
}
