import { useEffect, useMemo, useRef, useState } from 'react';
import Fuse from 'fuse.js';
import { Link } from 'react-router-dom';
import { tasks, topics } from '../lib/corpus';
import type { Task } from '../types';

interface SearchEntry {
  id: string;
  topicId: string;
  topicNum: string;
  topicTitle: string;
  text: string;
  full: string;
  level: Task['level'];
  num: number;
}

const levelLabel: Record<Task['level'], string> = {
  easy: 'Л',
  medium: 'С',
  hard: 'Т',
};

export function SearchModal({ onClose }: { onClose: () => void }) {
  const [q, setQ] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  const entries = useMemo<SearchEntry[]>(() => {
    const topicMap = new Map(topics.map(t => [t.id, t]));
    return tasks.map(t => {
      const tm = topicMap.get(t.topicId);
      return {
        id: t.id,
        topicId: t.topicId,
        topicNum: t.topicNum,
        topicTitle: tm?.title ?? '',
        text: t.text,
        full: `${t.text} ${t.solution?.steps ?? ''} ${t.solution?.answer ?? ''}`,
        level: t.level,
        num: t.num,
      };
    });
  }, []);

  const fuse = useMemo(
    () =>
      new Fuse(entries, {
        keys: [
          { name: 'text', weight: 0.7 },
          { name: 'full', weight: 0.3 },
        ],
        threshold: 0.34,
        ignoreLocation: true,
        minMatchCharLength: 2,
      }),
    [entries],
  );

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const results = useMemo(() => {
    if (q.trim().length < 2) return [];
    return fuse.search(q, { limit: 30 }).map(r => r.item);
  }, [q, fuse]);

  return (
    <div
      className="fixed inset-0 z-40 bg-ink-950/80 backdrop-blur p-4 md:p-10 flex items-start justify-center animate-fade-in"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl bg-ink-900 border border-ink-700/70 rounded-2xl shadow-2xl overflow-hidden mt-[6vh] md:mt-[10vh] animate-fade-up"
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 px-5 py-4 border-b border-ink-800">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-ink-400">
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          <input
            ref={inputRef}
            type="text"
            value={q}
            onChange={e => setQ(e.target.value)}
            placeholder="Искать по условиям и решениям…"
            className="flex-1 bg-transparent outline-none text-ink-100 font-serif text-lg placeholder:text-ink-500"
          />
          <kbd className="text-[10px] font-mono px-2 py-1 border border-ink-700 rounded text-ink-400">esc</kbd>
        </div>

        <div className="max-h-[60vh] overflow-y-auto scrollbar-thin">
          {q.trim().length < 2 ? (
            <div className="px-5 py-12 text-center text-ink-400 text-sm font-mono">
              Введите запрос для поиска по 1489 задачам
            </div>
          ) : results.length === 0 ? (
            <div className="px-5 py-12 text-center text-ink-400 text-sm font-mono">
              Ничего не нашлось
            </div>
          ) : (
            <ul className="divide-y divide-ink-800/70">
              {results.map(r => (
                <li key={r.id}>
                  <Link
                    to={`/topics/${r.topicId}#task-${r.id}`}
                    onClick={onClose}
                    className="block px-5 py-4 hover:bg-ink-800/40 transition-colors group"
                  >
                    <div className="flex items-baseline gap-3 mb-1">
                      <span className="font-mono text-[10px] text-ink-500">
                        {r.topicNum} · {r.id}
                      </span>
                      <span className={`text-[10px] font-mono uppercase ${
                        r.level === 'easy' ? 'text-signal-easy' : r.level === 'medium' ? 'text-signal-medium' : 'text-signal-hard'
                      }`}>
                        {levelLabel[r.level]}
                      </span>
                      <span className="text-[11px] text-ink-400 font-mono ml-auto truncate max-w-[200px]">
                        {r.topicTitle.slice(0, 32)}
                      </span>
                    </div>
                    <p className="text-sm text-ink-200 font-serif leading-snug line-clamp-2 group-hover:text-ink-100">
                      {r.text.slice(0, 220)}{r.text.length > 220 ? '…' : ''}
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
