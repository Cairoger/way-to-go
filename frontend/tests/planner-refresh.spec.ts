// Check actual reads and visible changes without relying on machine-specific timing.
import { expect, test, type Page, type WebSocketRoute } from '@playwright/test';
import { samples } from '../lib/samples';

test.use({ serviceWorkers: 'block' });

async function planner(page: Page) {
  const user = { id: 'owner', account_type: 'google', nickname: '小雨', version: 1 };
  const trip = {
    ...samples[0].trip,
    id: 'shared',
    owner_id: user.id,
    day_count: 2,
    place_count: 2,
  };
  const places = ['公園', '車站'].map((name, i) => ({
    id: 'p' + i,
    name,
    address: '',
    city: '臺北',
    tags: ['停留' + i],
    category: 'place',
    status: 'want',
    latitude: 25 + i / 100,
    longitude: 121,
    candidate: true,
    version: 1,
    editable_by: user.id,
    created_by: user.id,
  }));
  const days = [1, 2].map((n) => ({
    id: 'day' + n,
    day_number: n,
    timezone: 'Asia/Taipei',
    date: '2026-12-0' + n,
    items: places.map((place, position) => ({
      id: n + place.id,
      day_id: 'day' + n,
      place_id: place.id,
      timezone: 'Asia/Taipei',
      item_type: 'place',
      title: n + place.name,
      version: 1,
      editable_by: user.id,
      position,
    })),
  }));
  let socket!: WebSocketRoute;
  await page.routeWebSocket('**/ws/trips/**', (ws) => {
    socket = ws;
    ws.send(JSON.stringify({ type: 'presence', members: [user.id] }));
  });
  await page.route('https://tile.openstreetmap.org/**', (r) => r.abort());
  const reads: Record<string, number> = {};
  const responses: Record<string, unknown> = {
    '/auth/me': user,
    '/notifications': { items: [], preferences: {} },
    '/trips': [trip],
    '/trips/shared': trip,
    '/trips/shared/members': [{ ...user, role: 'owner' }],
    '/trips/shared/places': places,
    '/trips/shared/days': days,
    '/days/day1/weather': { available: true, place: '第一天', code: 0, min: 10, max: 15, rain: 0 },
    '/days/day2/weather': { available: true, place: '第二天', code: 1, min: 20, max: 25, rain: 10 },
  };
  await page.route('**/api/v1/**', (route) => {
    const path = new URL(route.request().url()).pathname.slice('/api/v1'.length);
    reads[path] = (reads[path] ?? 0) + 1;
    return route.fulfill({ json: responses[path] ?? [] });
  });
  await page.goto('/?trip=shared');
  await expect(page.locator('.wp-timeline h4')).toHaveText(['1公園', '1車站']);
  const tab = (name: string) => page.getByRole('button', { name, exact: true }).click();
  return {
    reads,
    days,
    places,
    tab,
    send: (type: string, resource_type?: string) =>
      socket.send(JSON.stringify({ type, resource_type })),
    disconnect: () => socket.close({ code: 1012 }),
  };
}

test('切換旅程工具保留資料與選定日期，僅重讀有變動的資料', async ({ page }) => {
  const { reads, days, tab, send } = await planner(page);
  await expect(page.locator('.wp-weather')).toContainText('第一天');
  await page.getByRole('button', { name: /Day 02/ }).click();
  await expect(page.locator('.wp-weather')).toContainText('第二天');
  await tab('候選景點');
  await page.getByRole('searchbox', { name: '篩選景點' }).fill('停留1');
  await expect(page.locator('.wp-place-card .wp-name')).toHaveText(['車站']);
  await tab('每日行程');
  await expect(page.locator('.wp-timeline h4')).toHaveText(['2公園', '2車站']);
  await tab('投票');
  await expect(page.getByRole('heading', { name: '旅程投票' })).toBeVisible();
  await tab('行前清單');
  await expect(page.locator('.prep-root')).toBeVisible();
  await tab('每日行程');
  await expect(page.locator('.wp-timeline h4')).toHaveText(['2公園', '2車站']);
  expect(reads['/trips/shared/days']).toBe(1);
  expect(reads['/trips/shared/places']).toBe(1);
  expect(reads['/trips/shared/members']).toBe(1);
  await expect(page.locator('.wp-weather')).toContainText('第二天');
  expect(reads['/days/day2/weather']).toBe(1);

  for (const type of [
    'finance',
    'files.changed',
    'tasks.changed',
    'comment.created',
    'poll.created',
  ])
    send(type);
  days[1].items[0].title = '旅伴新安排';
  send('item.updated');
  await expect(page.locator('.wp-timeline h4').first()).toHaveText('旅伴新安排');
  expect(reads['/trips/shared/days']).toBe(2);
  expect(reads['/trips/shared/places']).toBe(1);
  expect(reads['/days/day2/weather']).toBe(1);
  days[1].items[0].timezone = 'Asia/Tokyo';
  send('item.updated');
  await expect.poll(() => reads['/days/day2/weather']).toBe(2);
  send('resync');
  await expect.poll(() => reads['/trips/shared/places']).toBe(2);
  await expect.poll(() => reads['/trips/shared/days']).toBe(4);
});

test('分開更新兩類編輯鎖定，斷線重連後補讀錯過的變動', async ({ page }) => {
  const { reads, days, send, disconnect } = await planner(page);
  send('locks', 'place');
  await expect.poll(() => reads['/trips/shared/places']).toBe(2);
  expect(reads['/trips/shared/days']).toBe(1);
  send('locks', 'item');
  await expect.poll(() => reads['/trips/shared/days']).toBe(2);
  expect(reads['/trips/shared/places']).toBe(2);
  await disconnect();
  await expect(page.getByText(/重新連線中/)).toBeVisible();
  days[0].items[0].title = '斷線時新增的安排';
  await expect(page.locator('.wp-timeline h4').first()).toHaveText('斷線時新增的安排');
  await expect.poll(() => reads['/trips/shared/places']).toBe(3);
  await expect.poll(() => reads['/trips/shared/members']).toBe(2);
});

test('留言儲存成功後立即顯示，背景重讀失敗仍保留內容並可重試', async ({ page }) => {
  const { tab } = await planner(page);
  const comment = {
    id: 'c1',
    author_id: 'owner',
    nickname: '小雨',
    content: '搭早班車',
    parent_id: null,
    created_at: '2026-12-01T08:00:00Z',
    version: 1,
    deleted: false,
  };
  let reads = 0;
  await page.route('**/api/v1/trips/shared/comments', (route) => {
    if (route.request().method() === 'POST') return route.fulfill({ json: comment });
    reads++;
    if (reads === 1) return route.fulfill({ json: [] });
    if (reads === 2) return route.fulfill({ status: 503, json: { message: '稍後重讀' } });
    return route.fulfill({ json: [{ ...comment, version: 2, content: '搭第二班車' }] });
  });
  await tab('討論');
  await page.getByLabel('新增留言').fill(comment.content);
  await page.getByRole('button', { name: '送出留言' }).click();
  const alert = page.locator('.dc-root').getByRole('alert');
  await expect(alert).toContainText('稍後重讀');
  await expect(page.locator('.dc-comment')).toHaveCount(1);
  await expect(page.locator('.dc-comment')).toContainText(comment.content);
  await page.getByRole('button', { name: '重試' }).click();
  await expect(page.locator('.dc-comment')).toContainText('搭第二班車');
  await expect(alert).toHaveCount(0);
});

test('長清單可搜尋尾端的景點，清除篩選後恢復完整清單', async ({ page }) => {
  const { places, tab, send } = await planner(page);
  for (let i = places.length; i < 100; i++) {
    places.push({ ...places[0], id: 'p' + i, name: '候選地點' + i });
  }
  send('place.created');
  await tab('候選景點');
  const search = page.getByRole('searchbox', { name: '篩選景點' });
  const names = page.locator('.wp-place-card .wp-name');
  await search.fill('地點99');
  await expect(names).toHaveText(['候選地點99']);
  await search.clear();
  await expect(names).toHaveCount(100);
  await expect(names.last()).toHaveText('候選地點99');
});

test('切換地圖路線保留圖釘，仍即時反映旅伴更改的景點', async ({ page }) => {
  const { places, tab, send } = await planner(page);
  await tab('旅程地圖');
  const pins = page.locator('.wp-pin-wrap');
  await expect(pins).toHaveCount(2);
  const original = await pins.first().elementHandle();
  const route = page.getByLabel('行程序列連線');
  await route.selectOption('day1');
  await expect(page.locator('.leaflet-overlay-pane path')).toHaveCount(1);
  await route.selectOption('');
  await expect(page.locator('.leaflet-overlay-pane path')).toHaveCount(0);
  expect(await original!.evaluate((pin) => pin.isConnected)).toBe(true);
  places[1].name = '新站名';
  send('place.updated');
  await expect(page.locator('.wp-map-line strong')).toHaveText(['公園', '新站名']);
  await expect(pins).toHaveCount(2);
  expect(await original!.evaluate((pin) => pin.isConnected)).toBe(true);
});
