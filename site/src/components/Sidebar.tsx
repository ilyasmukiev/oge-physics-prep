import { NavLink, Link } from 'react-router-dom';
import { topics } from '../lib/corpus';
import { useProgress } from '../lib/useProgress';

function shortTitle(title: string): string {
  // First clause before дефис or запятая
  const cut = title.split(/[—\-,(]/)[0].trim();
  return cut.length > 32 ? cut.slice(0, 30) + '…' : cut;
}

export function Sidebar({ onOpenSearch }: { onOpenSearch: () => void }) {
  const progress = useProgress();
  const total = topics.reduce((acc, t) => acc + t.counts.total, 0);
  const solved = Object.values(progress).filter(p => p.status === 'solved').length;
  const pct = total ? Math.round((solved / total) * 100) : 0;

  return (
    <aside className="lg:fixed lg:inset-y-0 lg:left-0 lg:w-72 lg:border-r lg:border-ink-800/70 bg-ink-900/60 lg:bg-ink-900/40 backdrop-blur-sm">
      <div className="flex flex-col h-full px-5 py-6 gap-6">
        {/* Brand */}
        <Link to="/" className="group flex items-baseline gap-3">
          <span className="font-serif text-3xl text-accent font-bold tracking-tightest leading-none">φ</span>
          <div className="leading-tight">
            <div className="font-serif font-semibold text-lg text-ink-100 tracking-tight">ОГЭ Физика</div>
            <div className="text-[11px] uppercase tracking-[0.18em] text-ink-400 font-mono mt-0.5">corpus · 1489</div>
          </div>
        </Link>

        {/* Progress block */}
        <Link to="/" className="block group">
          <div className="flex items-baseline justify-between mb-2">
            <span className="text-[11px] uppercase tracking-[0.18em] text-ink-400 font-mono">Прогресс</span>
            <span className="font-mono text-xs text-ink-200">{solved}<span className="text-ink-500">/{total}</span></span>
          </div>
          <div className="h-1 bg-ink-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-accent transition-all duration-700 ease-out"
              style={{ width: `${pct}%` }}
            />
          </div>
          <div className="mt-1 font-mono text-[10px] text-ink-400">{pct}% решено</div>
        </Link>

        {/* Topic nav */}
        <nav className="flex-1 overflow-y-auto scrollbar-thin -mx-2 px-2">
          <div className="text-[11px] uppercase tracking-[0.18em] text-ink-400 font-mono mb-3 px-1">Темы</div>
          <ul className="space-y-0.5">
            {topics.map(t => {
              const topicSolved = t.counts.total
                ? Math.round(
                    (Object.entries(progress).filter(
                      ([id, r]) => id.startsWith(`${t.num}-`) && r.status === 'solved',
                    ).length /
                      t.counts.total) *
                      100,
                  )
                : 0;
              return (
                <li key={t.id}>
                  <NavLink
                    to={`/topics/${t.id}`}
                    className={({ isActive }) =>
                      `group flex items-baseline gap-3 px-3 py-2 rounded-md transition-colors ${
                        isActive
                          ? 'bg-ink-800/80 text-ink-100'
                          : 'text-ink-300 hover:bg-ink-800/40 hover:text-ink-100'
                      }`
                    }
                  >
                    <span className="font-mono text-[11px] text-ink-500 group-hover:text-accent w-5 shrink-0">
                      {t.num}
                    </span>
                    <span className="flex-1 text-sm font-medium leading-snug">{shortTitle(t.title)}</span>
                    <span className="font-mono text-[10px] text-ink-500 group-hover:text-ink-300">
                      {topicSolved}%
                    </span>
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </nav>

        {/* Actions */}
        <div className="space-y-2 pt-2">
          <Link
            to="/random"
            className="block w-full text-center px-4 py-3 rounded-md bg-accent text-ink-950 font-semibold hover:bg-accent/90 transition-colors text-sm"
          >
            Собрать пробник
          </Link>
          <button
            onClick={onOpenSearch}
            className="block w-full text-left px-3 py-2 rounded-md bg-ink-800/60 border border-ink-700/60 text-ink-300 text-sm hover:border-ink-600 hover:text-ink-100 transition-colors font-mono"
          >
            <span className="text-ink-400">Поиск </span>
            <kbd className="ml-1 px-1.5 py-0.5 text-[10px] bg-ink-900 border border-ink-700 rounded text-ink-300">⌘K</kbd>
          </button>
        </div>
      </div>
    </aside>
  );
}
