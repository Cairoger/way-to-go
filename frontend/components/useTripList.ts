import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import { errorText } from '../lib/trips';

// Immediately display a confirmed write while refreshing the full list in the
// background. Never overwrite a newer version that arrived before the response.
export function reconcile<T extends { id: string; version: number }>(
  rows: T[],
  change: T | string,
  newestFirst = false,
): T[] {
  if (typeof change === 'string') return rows.filter((row) => row.id !== change);
  const index = rows.findIndex((row) => row.id === change.id);
  if (index < 0) return newestFirst ? [change, ...rows] : [...rows, change];
  if (rows[index].version > change.version) return rows;
  const updated = [...rows];
  updated[index] = change;
  return updated;
}

// The owning TripDetail is keyed by account and trip. Keep the last successful
// read visible during updates and ignore late responses from older revisions.
export function useTripList<T>(path: string, version: number, enabled: boolean) {
  const request = useRef<AbortController | null>(null);
  const [list, setList] = useState<{ rows: T[]; version: number; error: string }>({
    rows: [],
    version: -1,
    error: '',
  });
  useEffect(() => {
    if (!enabled || list.version === version) return;
    const controller = new AbortController();
    request.current = controller;
    api<T[]>(path, 'GET', undefined, undefined, controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted) setList({ rows, version, error: '' });
      })
      .catch((error) => {
        if (!controller.signal.aborted) setList((old) => ({ ...old, error: errorText(error) }));
      });
    return () => controller.abort();
  }, [enabled, path, version, list.version]);
  // The write response is authoritative immediately. A GET started before it
  // must not roll back the saved row while the refresh event is in flight.
  function apply(update: (rows: T[]) => T[]) {
    request.current?.abort();
    setList((old) => ({ ...old, rows: update(old.rows) }));
  }
  return [list, apply] as const;
}
