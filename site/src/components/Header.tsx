import { useLocation, Link } from 'react-router-dom';
import { topics } from '../lib/corpus';
import { useProgress } from '../lib/useProgress';

export function Header({ onOpenSearch }: { onOpenSearch: () => void }) {
  const loc = useLocation();
  const progress = useProgress();

  const m = loc.pathname.match(/^\/topics\/(.+)$/);
  const currentTopic = m ? topics.find(t => t.id === m[1]) : null;

  let label = 'Главная';
  let sub: string | null = null;
  if (currentTopic) {
    const topicSolved = Object.entries(progress).filter(
      ([id, r]) => id.startsWith(`${currentTopic.num}-`) && r.status === 'solved',
    ).length;
    label = `Тема ${currentTopic.num}`;
    sub = `${topicSolved} / ${currentTopic.counts.total} решено`;
  } else if (loc.pathname === '/random') {
    label = 'Пробник';
    sub = '25 случайных задач · 180 мин';
  }

  return (
    <header className="sticky top-0 z-20 bg-ink-950 border-b border-ink-800">
      <div className="px-5 md:px-10 lg:px-14 py-3 flex items-center gap-4">
        <Link to="/" className="lg:hidden font-serif text-2xl text-accent leading-none">
          φ
        </Link>
        <div className="flex-1 min-w-0">
          <div className="text-[10px] uppercase tracking-[0.2em] text-ink-400 font-mono">{label}</div>
          {sub && (
            <div className="text-xs text-ink-300 font-mono truncate">{sub}</div>
          )}
        </div>
        <button
          onClick={onOpenSearch}
          aria-label="Открыть поиск"
          className="p-2 rounded-md text-ink-300 hover:text-accent hover:bg-ink-800/50 transition-colors"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.3-4.3" />
          </svg>
        </button>
      </div>
    </header>
  );
}
