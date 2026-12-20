import { expect, it } from 'vitest';
import { reconcile } from '../components/useTripList';
import { initialVersions, refreshVersions } from '../lib/tripChanges';

it('combines a write and its live updates without dropping related changes', () => {
  const first = refreshVersions(initialVersions, ['item', 'item.updated', 'locks.item']);
  expect(first).toEqual({ ...initialVersions, days: 1, files: 1 });
  const second = refreshVersions(first, ['poll.adopted', 'place.deleted', 'poll.closed']);
  expect(second).toEqual({ ...first, days: 2, polls: 1, metadata: 1, places: 1 });
  expect(initialVersions.days).toBe(0);
});

it('keeps later edits, inserts in display order and handles repeated confirmations', () => {
  const rows = [
    { id: 'a', version: 2 },
    { id: 'b', version: 1 },
  ];
  const saved = { id: 'a', version: 3 };
  expect(reconcile(rows, { id: 'a', version: 1 })).toBe(rows);
  const updated = reconcile(rows, saved);
  expect(updated).toEqual([saved, rows[1]]);
  expect(reconcile(updated, saved)).toEqual(updated);
  expect(reconcile(updated, 'a')).toEqual([rows[1]]);
  const next = { id: 'c', version: 1 };
  expect(reconcile(updated, next)).toEqual([...updated, next]);
  expect(reconcile(updated, next, true)).toEqual([next, ...updated]);
  expect(rows[0].version).toBe(2);
});

it('refreshes attachments and their consumers without invalidating the itinerary', () => {
  expect(refreshVersions(initialVersions, ['files.changed', 'comment.created'])).toEqual({
    ...initialVersions,
    comments: 1,
    tasks: 1,
    files: 1,
  });
});

it('refreshes both lists for older lock messages and everything on access changes or resync', () => {
  expect(refreshVersions(initialVersions, ['locks'])).toEqual({
    ...initialVersions,
    days: 1,
    places: 1,
  });
  for (const event of ['members', 'trip', 'resync', 'unknown']) {
    expect(Object.values(refreshVersions(initialVersions, [event])).every((v) => v === 1)).toBe(
      true,
    );
  }
});
