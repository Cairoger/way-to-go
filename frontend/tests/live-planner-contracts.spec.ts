import { expect, type APIRequestContext } from '@playwright/test';
import { hasDisposableOwner, test } from './disposable-owner';

test.skip(!hasDisposableOwner, '需要隔離服務與本機測試帳號');
test.use({ serviceWorkers: 'block' });

async function send(api: APIRequestContext, path: string, data: object, method = 'POST') {
  const reply = await api.fetch('/api/v1' + path, {
    headers: { 'X-Requested-With': 'WayToGo' },
    method,
    data,
  });
  await expect(reply).toBeOK();
  return reply.status() === 204 ? null : reply.json();
}

test('手動郵件只帶入這次簽發的邀請，撤銷後取消入口', async ({ page }) => {
  const title = '早午餐 & 午茶 #1 + 散步';
  const trip = await send(page.request, '/trips', { title });
  await page.goto('/?trip=' + trip.id);
  await page.getByRole('button', { name: '旅伴', exact: true }).click();
  const draft = page.getByRole('link', { name: '用 Email 邀請' });
  await expect(draft).toHaveCount(0);
  await page.getByRole('button', { name: '產生邀請' }).click();
  const url = await page.getByRole('textbox', { name: '邀請連結' }).inputValue();
  const code = new URL(url).searchParams.get('invite');
  expect(code).toBeTruthy();
  await expect(draft).toBeVisible();
  const message = new URL((await draft.getAttribute('href'))!);
  expect(message.protocol).toBe('mailto:');
  expect(message.pathname).toBe('');
  expect([...message.searchParams.keys()].sort()).toEqual(['body', 'subject']);
  expect(message.searchParams.get('subject')).toContain(title);
  expect(message.searchParams.get('body')).toContain(url);
  expect(message.searchParams.get('body')).toContain('邀請碼：' + code);
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: /撤銷/ }).click();
  await expect(page.getByText('邀請已撤銷。')).toBeVisible();
  await expect(draft).toHaveCount(0);
});

test('在線旅伴不必重整即可看到活動新增、修改及刪除', async ({ page, browser, baseURL }) => {
  const api = page.request;
  const trip = await send(api, '/trips', { title: '同行即時行程' });
  const base = '/trips/' + trip.id;
  const [day] = await (await api.get('/api/v1' + base + '/days')).json();
  const items = '/days/' + day.id + '/items';
  await send(api, items, { title: '集合' });
  const { code } = await send(api, base + '/invitations', {});
  const guest = await browser.newContext({ baseURL, serviceWorkers: 'block' });
  try {
    await send(guest.request, '/auth/guest', { code, nickname: '旅伴讀者' });
    const reader = await guest.newPage();
    // A delayed lock refresh can update the DOM even if the edit notification is missing.
    const updates: { type: string; resource_id: string }[] = [];
    reader.on('websocket', (socket) => {
      if (!socket.url().endsWith('/ws/trips/' + trip.id)) return;
      socket.on('framereceived', ({ payload }) => {
        if (typeof payload !== 'string') return;
        const event = JSON.parse(payload);
        if (event.type?.startsWith('item.')) updates.push(event);
      });
    });
    await reader.goto('/?trip=' + trip.id);
    await reader.getByRole('button', { name: '每日行程', exact: true }).click();
    await expect(reader.getByText(/即時同步/).first()).toBeVisible();
    const titles = reader.locator('.wp-timeline h4');
    await expect(titles).toHaveText(['集合']);
    const item = await send(api, items, { title: '車站' });
    const path = '/itinerary-items/' + item.id;
    const lease = async () =>
      send(api, '/edit-leases', { resource_type: 'item', resource_id: item.id });
    await expect(titles).toHaveText(['集合', '車站']);
    const updated = await send(
      api,
      path,
      { title: '碼頭', version: item.version, lease_id: (await lease()).id },
      'PATCH',
    );
    await expect(titles).toHaveText(['集合', '碼頭']);
    await send(api, path, { version: updated.version, lease_id: (await lease()).id }, 'DELETE');
    await expect(titles).toHaveText(['集合']);
    await expect
      .poll(() => updates.filter((e) => e.resource_id === item.id).map((e) => e.type))
      .toEqual(['item.created', 'item.updated', 'item.deleted']);
  } finally {
    await guest.close();
  }
});

test('無預報及底圖時仍可讀取各類地點，虛線按行程而非建立順序繪製', async ({ page, baseURL }) => {
  const api = page.request;
  const date = '2032-04-10';
  const trip = await send(api, '/trips', { title: '離線地圖', start_date: date, end_date: date });
  const base = '/trips/' + trip.id;
  const [day] = await (await api.get('/api/v1' + base + '/days')).json();
  const places: { id: string; name: string }[] = [];
  for (const data of [
    { name: '點心舖', category: 'food', latitude: 25.02, longitude: 121.51 },
    { name: '旅店', category: 'stay', latitude: 25.01, longitude: 121.53 },
    { name: '美術館', category: 'place', latitude: 25.01, longitude: 121.49 },
    { name: '地址待補', category: 'custom' },
  ])
    places.push(await send(api, base + '/places', data));
  for (const stop of [places[2], places[3], places[0], places[1]]) {
    await send(api, '/days/' + day.id + '/items', {
      title: stop.name,
      item_type: 'place',
      place_id: stop.id,
    });
  }
  await page.route('**/days/*/weather', (route) => route.fulfill({ json: { available: false } }));
  await page.route('**/*', (route) => {
    const u = new URL(route.request().url());
    return route.request().resourceType() === 'image' && u.origin !== new URL(baseURL!).origin
      ? route.abort()
      : route.fallback();
  });
  await page.goto('/?trip=' + trip.id);
  await page.getByRole('button', { name: '每日行程', exact: true }).click();
  await expect(page.getByText('尚無可用天氣預報')).toBeVisible();
  await page.getByRole('button', { name: '旅程地圖' }).click();
  const map = page.getByLabel('旅程景點地圖');
  await expect(map).toBeVisible();
  await expect(page.getByText(/1 個景點尚未填寫座標/)).toBeVisible();
  await expect(page.getByText(/底圖暫時無法載入/)).toBeVisible();
  await expect(map.locator('.wp-pin')).toHaveCount(3);
  const line = map.locator('.leaflet-overlay-pane path');
  await expect(line).toHaveCount(0);
  await page.getByLabel('行程序列連線').selectOption(day.id);
  await expect(page.getByText(/虛線依行程順序.+實際道路請參考導航/)).toBeVisible();
  await expect(line).toBeVisible();
  await expect(line).toHaveAttribute('stroke-dasharray', /\d/);
  // Compare the ends and midpoint of the actual SVG path with the visible marker positions.
  await expect
    .poll(() =>
      map.evaluate((host) => {
        const path = host.querySelector<SVGPathElement>('.leaflet-overlay-pane path');
        const transform = path?.getScreenCTM();
        if (!path || !transform) return [];
        const pins = [...host.querySelectorAll('.wp-pin')];
        return [0, 0.5, 1].map((ratio) => {
          const point = path
            .getPointAtLength(ratio * path.getTotalLength())
            .matrixTransform(transform);
          return pins.find((pin) => {
            const b = pin.getBoundingClientRect();
            return Math.hypot(b.x + b.width / 2 - point.x, b.y + b.height / 2 - point.y) < 12;
          })?.textContent;
        });
      }),
    )
    .toEqual(['景', '餐', '住']);
  await page.getByLabel('行程序列連線').selectOption('');
  await expect(line).toHaveCount(0);
  await expect(map.locator('.wp-pin')).toHaveCount(3);
});
