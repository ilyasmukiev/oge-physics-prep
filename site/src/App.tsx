import { useEffect, useState } from 'react';
import { HashRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Layout } from './components/Layout';
import { HomePage } from './pages/HomePage';
import { TopicPage } from './pages/TopicPage';
import { RandomPage } from './pages/RandomPage';
import { SearchModal } from './components/SearchModal';

export function App() {
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen(prev => !prev);
      }
      if (e.key === 'Escape') setSearchOpen(false);
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  return (
    <HashRouter>
      <Layout onOpenSearch={() => setSearchOpen(true)}>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/topics/:id" element={<TopicPage />} />
          <Route path="/random" element={<RandomPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
      {searchOpen && <SearchModal onClose={() => setSearchOpen(false)} />}
    </HashRouter>
  );
}
