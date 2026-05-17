import { type ReactNode } from 'react';
import { Sidebar } from './Sidebar';
import { Header } from './Header';

export function Layout({
  children,
  onOpenSearch,
}: {
  children: ReactNode;
  onOpenSearch: () => void;
}) {
  return (
    <div className="min-h-screen flex flex-col lg:flex-row">
      <Sidebar onOpenSearch={onOpenSearch} />
      <div className="flex-1 lg:ml-72 flex flex-col min-w-0">
        <Header onOpenSearch={onOpenSearch} />
        <main className="flex-1 px-5 md:px-10 lg:px-14 py-8 md:py-12 max-w-5xl w-full mx-auto">
          {children}
        </main>
        <footer className="px-5 md:px-10 lg:px-14 py-8 text-ink-400 text-xs font-mono border-t border-ink-800/60 mt-12">
          <div className="flex flex-wrap gap-x-6 gap-y-2 items-center">
            <span>Корпус ОГЭ-физика · 1489 задач</span>
            <span className="text-ink-500">Cmd/Ctrl+K — поиск</span>
            <span className="text-ink-500 ml-auto">Прогресс хранится локально</span>
          </div>
        </footer>
      </div>
    </div>
  );
}
