import type { ProgressMap, ProgressStatus } from '../types';

const KEY = 'oge-physics-progress-v1';
const EVENT = 'oge:progress-change';

export function readProgress(): ProgressMap {
  if (typeof localStorage === 'undefined') return {};
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as ProgressMap) : {};
  } catch {
    return {};
  }
}

export function writeProgress(map: ProgressMap): void {
  localStorage.setItem(KEY, JSON.stringify(map));
  window.dispatchEvent(new Event(EVENT));
}

export function setStatus(taskId: string, status: ProgressStatus | null): void {
  const map = readProgress();
  if (status === null) delete map[taskId];
  else map[taskId] = { status, ts: Date.now() };
  writeProgress(map);
}

export function subscribe(cb: () => void): () => void {
  const handler = () => cb();
  window.addEventListener(EVENT, handler);
  window.addEventListener('storage', handler);
  return () => {
    window.removeEventListener(EVENT, handler);
    window.removeEventListener('storage', handler);
  };
}

export function clearAll(): void {
  localStorage.removeItem(KEY);
  window.dispatchEvent(new Event(EVENT));
}
