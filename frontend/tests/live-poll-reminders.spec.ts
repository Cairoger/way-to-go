import { expect, type Page } from '@playwright/test';
import { hasDisposableOwner, test } from './disposable-owner';

test.skip(!hasDisposableOwner, '請使用隔離的本機測試服務。');
test.use({ serviceWorkers: 'block' });

async function post(page: Page, path: string, data: object) {
  const response = await page.request.post('/api/v1' + path, {
    headers: { 'X-Requested-With': 'WayToGo' },
    data,
  });
  await expect(response).toBeOK();
  return response.json();
}

async function joinTrip(owner: Page, guest: Page, title: string) {
  const trip = await post(owner, '/trips', { title });
  const invitation = await post(owner, '/trips/' + trip.id + '/invitations', {});
  await post(guest, '/auth/guest', { code: invitation.code, nickname: '小晴' });
  return trip.id;
}

function createPoll(page: Page, trip: string, title: string, hours?: number) {
  return post(page, '/trips/' + trip + '/polls', {
    title,
    mode: 'single',
    kind: 'place',
    options: [{ text: '海邊' }, { text: '美術館' }],
    deadline: hours ? new Date(Date.now() + hours * 3600000).toISOString() : null,
  });
}

const bell = (page: Page) => page.getByRole('button', { name: /^通知中心/ });
const center = (page: Page) => page.getByRole('dialog', { name: '通知中心' });

test('手機上查看即將截止的投票，已讀後仍能定位投票，投票後提醒消失', async ({
  browser,
  page: owner,
  baseURL,
}) => {
  const context = await browser.newContext({
    baseURL,
    serviceWorkers: 'block',
    viewport: { width: 375, height: 740 },
  });
  try {
    const guest = await context.newPage();
    const trip = await joinTrip(owner, guest, '台南慢旅行');
    const title = '週六下午去哪裡？';
    const poll = await createPoll(owner, trip, title, 6);
    await createPoll(owner, trip, '第二天的行程', 48);
    await guest.goto('/?trip=' + trip + '&section=comments');
    await expect(bell(guest)).toHaveAccessibleName('通知中心，1 則未讀');
    await bell(guest).click();
    const dialog = center(guest);
    await expect(dialog.getByText('投票即將截止')).toBeVisible();
    await expect(dialog.getByText('第二天的行程')).toHaveCount(0);
    await expect(dialog.getByText('提醒管理')).toHaveCount(0);
    expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBeTruthy();
    await dialog.getByRole('button', { name: '標為已讀' }).click();
    await expect(dialog.getByRole('button', { name: '標為已讀' })).toHaveCount(0);
    await guest.reload();
    await bell(guest).click();
    await expect(dialog.getByText(title)).toBeVisible();
    await expect(dialog.getByRole('button', { name: '標為已讀' })).toHaveCount(0);
    await dialog.getByRole('button', { name: /前往投票/ }).click();
    await expect(guest).toHaveURL(new RegExp('section=polls#poll-' + poll.id + '$'));
    const card = guest.locator('#poll-' + poll.id);
    await expect(card).toBeFocused();
    await expect(card.getByRole('heading', { name: title })).toBeInViewport();
    await expect(card.getByText('提醒未投票者')).toHaveCount(0);
    await card.getByLabel('美術館').check();
    await card.getByRole('button', { name: '送出選票' }).click();
    await expect(card.getByText('更新選票')).toBeVisible();
    await bell(guest).click();
    await expect(dialog.getByText('目前沒有通知')).toBeVisible();
    await post(owner, '/polls/' + poll.id + '/close', { version: poll.version });
  } finally {
    await context.close();
  }
});

test('管理員可提醒其他人發起的投票，尊重個人設定、確認與重送限制', async ({
  browser,
  page: owner,
  baseURL,
}) => {
  const context = await browser.newContext({ baseURL, serviceWorkers: 'block' });
  try {
    const guest = await context.newPage();
    const trip = await joinTrip(owner, guest, '花蓮小旅行');
    const title = '一起決定下午的行程';
    const poll = await createPoll(guest, trip, title);
    const url = '/?trip=' + trip + '&section=polls';
    await Promise.all([owner.goto(url), guest.goto(url)]);
    await expect(owner.getByText(/2 人在線/)).toBeVisible();
    const guestCard = guest.locator('#poll-' + poll.id);
    await expect(guestCard.getByText('結束本輪')).toBeVisible();
    await expect(guestCard.getByText('提醒未投票者')).toHaveCount(0);
    await bell(guest).click();
    const preference = center(guest).getByRole('checkbox', { name: /接收投票提醒/ });
    await preference.uncheck();
    await expect(preference).not.toBeChecked();
    await expect(preference).toBeEnabled();
    await expect(center(guest).getByLabel('接收旅伴提及通知')).toBeChecked();
    await bell(owner).click();
    const manager = center(owner);
    await manager.getByRole('button', { name: '提醒管理' }).click();
    const row = manager.getByRole('article').filter({ hasText: title });
    const remind = row.getByRole('button', { name: '提醒未投票者' });
    await expect(remind).toBeDisabled();
    await preference.check();
    await expect(preference).toBeChecked();
    await expect(preference).toBeEnabled();
    await center(guest).getByRole('button', { name: '關閉', exact: true }).click();
    await manager.getByRole('button', { name: '重新整理' }).click();
    await expect(row.getByText('可提醒 1 人')).toBeVisible();
    await remind.click();
    await row.getByRole('button', { name: '取消' }).click();
    await expect(bell(guest)).toHaveAccessibleName('通知中心');
    await remind.click();
    await owner.setViewportSize({ width: 360, height: 720 });
    await expect(row.getByRole('button', { name: '確認送出' })).toBeVisible();
    expect(await manager.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBeTruthy();
    await row.getByRole('button', { name: '確認送出' }).scrollIntoViewIfNeeded();
    await owner.setViewportSize({ width: 1280, height: 720 });
    await row.getByRole('button', { name: '確認送出' }).click();
    await expect(row.getByText('已通知 1 位旅伴')).toBeVisible();
    await expect(remind).toBeDisabled();
    await expect(bell(guest)).toHaveAccessibleName('通知中心，1 則未讀');
    await bell(guest).click();
    await expect(center(guest).getByText('管理員提醒', { exact: true })).toBeVisible();
    await expect(center(guest).getByText('未設定截止時間')).toBeVisible();
    await manager.getByRole('button', { name: '關閉', exact: true }).click();
    const ownerCard = owner.locator('#poll-' + poll.id);
    await ownerCard.getByRole('button', { name: '提醒未投票者' }).click();
    await ownerCard.getByRole('button', { name: '確認送出' }).click();
    await expect(ownerCard.getByText('目前沒有可提醒的旅伴')).toBeVisible();
    await post(guest, '/polls/' + poll.id + '/close', { version: poll.version });
    await expect(center(guest).getByText('目前沒有通知')).toBeVisible();
    await expect(ownerCard.getByText('提醒未投票者')).toHaveCount(0);
  } finally {
    await context.close();
  }
});

test('通知中心保持開啟時自動移除剛到期的投票', async ({ page }) => {
  const trip = await post(page, '/trips', { title: '週末快閃' });
  await page.goto('/?trip=' + trip.id + '&section=comments');
  await expect(page.getByText(/即時同步/)).toBeVisible();
  await bell(page).click();
  const dialog = center(page);
  const title = '決定最佳看海時段';
  await createPoll(page, trip.id, title, 7 / 3600);
  await expect(dialog.getByText(title)).toBeVisible();
  await expect(dialog.getByText(title)).toHaveCount(0, { timeout: 12000 });
  await dialog.getByRole('button', { name: '提醒管理' }).click();
  await expect(dialog.getByText('進行中的投票', { exact: true })).toBeVisible();
  await expect(dialog.getByText(title)).toHaveCount(0);
});
