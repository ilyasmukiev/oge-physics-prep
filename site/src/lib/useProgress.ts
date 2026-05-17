import { useEffect, useState } from 'react';
import { readProgress, subscribe } from './progress';
import type { ProgressMap } from '../types';

export function useProgress(): ProgressMap {
  const [map, setMap] = useState<ProgressMap>(() => readProgress());
  useEffect(() => subscribe(() => setMap(readProgress())), []);
  return map;
}
