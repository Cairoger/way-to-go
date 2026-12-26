// Exercise the real UI, sockets and PostgreSQL with one owner and four guest sessions.
import { expect, type Locator, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { hasDisposableOwner, test as ownerTest } from './disposable-owner';
import { bell, center, createPoll, enableTripDisconnect, expectOnline } from './live-trip';

type Member = { page: Page; id: string };
type Group = { trip: string; members: Member[] };
type Poll = {
  id: string;
  version: number;
  rounds: {
    id: string;
    title: string;
    deadline: string | null;
    options: { id: string; text: string }[];
  }[];
};
type Vote = [Member, number];
const button = (root: Page | Locator, name: string) =>
  root.getByRole('button', { name, exact: true });
const card = (page: Page, poll: Poll) => page.locator('#poll-' + poll.id);
const headers = { 'X-Requested-With': 'WayToGo' };
const origin = new URL(process.env.E2E_ORIGIN || 'http://localhost:3000');
const ready =
  hasDisposableOwner &&
  process.env.E2E_POLL_DB &&
  ['127.0.0.1', 'localhost', '[::1]'].includes(origin.hostname);

async function get(page: Page, path: string) {
  const response = await page.request.get('/api/v1' + path);
  await expect(response).toBeOK();
  return response.json();
}

const test = ownerTest.extend<{ group: Group }>({
  group: async ({ page: owner, browser, baseURL }, provide) => {
    const names = ['旅伴 A', '旅伴 B', '旅伴 C', '旅伴 D'];
    const guests = await Promise.all(
      names.map(() => browser.newContext({ baseURL, serviceWorkers: 'block' })),
    );
    try {
      await enableTripDisconnect(guests[3]);
      const pages = [owner, ...(await Promise.all(guests.map((c) => c.newPage())))];
      const title = '五人同行 ' + Date.now();
      await owner.goto('/');
      await button(owner, '建立旅程').click();
      const form = owner.getByRole('dialog', { name: '建立旅程' });
      await form.getByLabel('旅程名稱').fill(title);
      const created = owner.waitForResponse(
        (r) => r.url().endsWith('/api/v1/trips') && r.request().method() === 'POST',
      );
      await button(form, '建立旅程').click();
      expect((await created).status()).toBe(201);
      const trip = await (await created).json();
      await button(owner, '旅伴').click();
      await button(owner, '產生邀請').click();
      const invite = await owner.getByLabel('邀請連結').inputValue();
      expect(new URL(invite).origin).toBe(origin.origin);
      await Promise.all(
        pages.slice(1).map(async (page, i) => {
          await page.goto(invite);
          const join = page.getByRole('dialog', { name: '加入旅程' });
          await join.getByLabel('你的暱稱').fill(names[i]);
          await button(join, '加入旅程').click();
          await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
        }),
      );

      const members = await Promise.all(
        pages.map(async (page, i) => {
          const me = await get(page, '/auth/me');
          expect(me).toMatchObject(
            i === 0
              ? { id: trip.owner_id, account_type: 'local_test' }
              : { nickname: names[i - 1], account_type: 'guest' },
          );
          await button(page, '投票').click();
          await expect(button(page, '發起投票')).toBeVisible();
          return { page, id: me.id as string };
        }),
      );
      expect(new Set(members.map((m) => m.id)).size).toBe(5);
      await expectOnline(pages);
      await provide({ trip: trip.id, members });
    } finally {
      await Promise.all(guests.map((c) => c.close()));
    }
  },
});
test.skip(!ready, '五人測試需要本機隔離服務、測試帳號與 PostgreSQL。');
test.use({ serviceWorkers: 'block' });
test.beforeEach(() => test.setTimeout(150000));

async function startPoll({ trip, members }: Group, topic: string) {
  const owner = members[0].page;
  // The owner's management panel also lists open polls from previous runs.
  const title = topic + ' ' + trip.slice(0, 8);
  await button(owner, '發起投票').click();
  const form = owner.locator('form').filter({ has: owner.getByLabel('投票主題') });
  await form.getByLabel('投票主題').fill(title);
  await form.getByLabel('手動輸入選項').fill('海邊\n美術館');
  const created = owner.waitForResponse(
    (r) => r.url().endsWith('/trips/' + trip + '/polls') && r.request().method() === 'POST',
  );
  await button(form, '發起投票').click();
  expect((await created).status()).toBe(201);
  const poll: Poll = await (await created).json();
  expect(poll.rounds[0].deadline).toBeNull();
  await Promise.all(
    members.map(({ page }) =>
      expect(card(page, poll).getByRole('heading', { name: title })).toBeVisible(),
    ),
  );
  return poll;
}

// Release the real PUTs together only once every browser has submitted its form.
async function voteTogether(poll: Poll, votes: Vote[]) {
  const url = '**/api/v1/polls/' + poll.id + '/ballot';
  let release!: () => void;
  const readyToSend = new Promise<void>((resolve) => {
    release = resolve;
  });
  let waiting = 0;
  await Promise.all(
    votes.map(async ([{ page }, index]) => {
      const option = poll.rounds[0].options[index];
      const panel = card(page, poll);
      await panel.getByLabel(option.text, { exact: true }).check();
      await page.route(
        url,
        async (route) => {
          if (++waiting === votes.length) release();
          await readyToSend;
          await route.continue();
        },
        { times: 1 },
      );
      const saved = page.waitForResponse(url);
      await button(panel, '送出選票').click();
      const response = await saved;
      expect(response.request().method()).toBe('PUT');
      expect(response.status()).toBe(200);
      const round = (await response.json()).rounds[0];
      expect(round).not.toHaveProperty('results');
      expect(round).toMatchObject({
        ballot_version: 1,
        my_choices: [option.id],
      });
      await expect(button(panel, '更新選票')).toBeVisible();
    }),
  );
  expect(waiting).toBe(votes.length);
}

// Query through a fresh connection, independently of the API responses and page state.
function storage(poll: Poll) {
  const compose = process.env.E2E_POLL_DB === 'compose';
  const program = compose ? 'docker' : process.env.E2E_PYTHON!;
  const args = compose
    ? ['compose', 'exec', '-T', '-e', 'E2E_POLL_DB=compose', 'api', 'python']
    : [];
  const result = execFileSync(program, [...args, '-', poll.rounds[0].id], {
    cwd: resolve('..'),
    input: readFileSync('../backend/check_poll_storage.py'),
    encoding: 'utf8',
    windowsHide: true,
    timeout: 15000,
  });
  return JSON.parse(result) as { votes: [string, string, number][]; sent: [string, string][] };
}

function expectStoredVotes(poll: Poll, votes: Vote[]) {
  const expected = votes.map(([member, index]) => [member.id, poll.rounds[0].options[index].id, 1]);
  expect(storage(poll).votes).toEqual(expected.sort());
}

test('擁有者建立旅程並邀請四人，五人並行投票後同步看到開票結果', async ({ group }) => {
  const [owner, a, b, c, d] = group.members;
  const poll = await startPoll(group, '一起決定第一站');
  const votes: Vote[] = [
    [owner, 0],
    [a, 1],
    [b, 0],
    [c, 1],
    [d, 0],
  ];
  await voteTogether(poll, votes);
  expectStoredVotes(poll, votes);

  const ownerCard = card(owner.page, poll);
  await test.step('同一輪重新渲染後，五人各自只有一份選票且保留原選項', async () => {
    // Force a render without changing either version. The owner's first ballot
    // and the reminder control both have version 1, but must remain separate.
    await button(ownerCard, '編輯規則').click();
    const title = ownerCard.getByLabel('投票主題');
    await expect(title).toHaveValue(poll.rounds[0].title);
    await button(ownerCard, '取消').click();
    await expect(title).toHaveCount(0);
    await expect(button(ownerCard, '提醒未投票者')).toHaveCount(1);
    await Promise.all(
      votes.map(async ([{ page }, index]) => {
        const panel = card(page, poll);
        await expect(panel).toHaveCount(1);
        await expect(button(panel, '更新選票')).toHaveCount(1);
        await expect(button(panel, '送出選票')).toHaveCount(0);
        await expect(panel.getByRole('radio')).toHaveCount(2);
        await expect(
          panel.getByLabel(poll.rounds[0].options[index].text, { exact: true }),
        ).toBeChecked();
      }),
    );
  });

  owner.page.once('dialog', (dialog) => dialog.accept());
  await button(ownerCard, '結束本輪').click();
  await Promise.all(
    group.members.map(async ({ page }) => {
      const result = card(page, poll);
      await expect(result.getByText('成員選票（5）')).toBeVisible();
      await expect(button(result, '更新選票')).toHaveCount(0);
      await expect(result.getByRole('radio')).toHaveCount(0);
      await expect(result.getByRole('progressbar', { name: '海邊 得票' })).toHaveAttribute(
        'value',
        '3',
      );
      await expect(result.getByRole('progressbar', { name: '美術館 得票' })).toHaveAttribute(
        'value',
        '2',
      );
    }),
  );
});

async function optOut({ page }: Member) {
  await bell(page).click();
  const dialog = center(page);
  await expect(button(dialog, '提醒管理')).toHaveCount(0);
  const checkbox = dialog.getByRole('checkbox', { name: /接收投票提醒/ });
  await expect(checkbox).toBeChecked();
  const saved = page.waitForResponse('**/api/v1/notifications/preferences');
  await checkbox.uncheck();
  expect((await saved).status()).toBe(200);
  await expect(checkbox).toBeEnabled();
  await expect(checkbox).not.toBeChecked();
  expect((await get(page, '/notifications')).preferences).toMatchObject({
    poll_reminders: false,
    mentions: true,
  });
  await button(dialog, '關閉').click();
}

async function manage(owner: Member, poll: Poll, count: number) {
  await bell(owner.page).click();
  const dialog = center(owner.page);
  await button(dialog, '提醒管理').click();
  const row = dialog.getByRole('article').filter({ hasText: poll.rounds[0].title });
  await expect(row.getByText('可提醒 ' + count + ' 人')).toBeVisible();
  await button(row, '提醒未投票者').click();
  await expect(row.getByText('向 ' + count + ' 位尚未投票的旅伴送出站內提醒？')).toBeVisible();
  return row;
}

async function confirmSend(panel: Locator, poll: Poll, count: number) {
  const sent = panel.page().waitForResponse('**/api/v1/polls/' + poll.id + '/remind');
  await button(panel, '確認送出').click();
  const response = await sent;
  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual({ sent_count: count });
  await expect(
    panel.getByText(count ? '已通知 ' + count + ' 位旅伴' : '目前沒有可提醒的旅伴'),
  ).toBeVisible();
}

async function expectInboxes(group: Group, poll: Poll, recipients: Member[], source = 'manual') {
  await Promise.all(
    group.members.map(async (member) => {
      const { items } = await get(member.page, '/notifications');
      const notices = items.filter((item: { poll_id?: string }) => item.poll_id === poll.id);
      expect(notices, 'inbox of ' + member.id).toEqual(
        recipients.includes(member)
          ? [expect.objectContaining({ round_id: poll.rounds[0].id, source, read: false })]
          : [],
      );
    }),
  );
}

function requestReminder(member: Member, poll: Poll) {
  return member.page.request.post('/api/v1/polls/' + poll.id + '/remind', {
    headers,
    data: { version: poll.version, round_id: poll.rounds[0].id },
  });
}

test('無期限投票只提醒 D，重送不重複，從通知中心投票後移除提醒', async ({ group }) => {
  const [owner, a, b, c, d] = group.members;
  const poll = await startPoll(group, '第二天去哪裡');
  await expect(button(card(a.page, poll), '提醒未投票者')).toHaveCount(0);
  const forbidden = await requestReminder(a, poll);
  expect(forbidden.status()).toBe(403);
  expect((await forbidden.json()).code).toBe('OWNER_REQUIRED');

  const votes: Vote[] = [
    [a, 0],
    [b, 1],
  ];
  await Promise.all([voteTogether(poll, votes), optOut(c), button(d.page, '討論').click()]);
  await expect(d.page.getByLabel('新增留言')).toBeVisible();
  expectStoredVotes(poll, votes);
  const row = await manage(owner, poll, 1);
  await expectInboxes(group, poll, []);
  await confirmSend(row, poll, 1);
  await expect(button(row, '提醒未投票者')).toBeDisabled();
  await expect(bell(d.page)).toHaveAccessibleName('通知中心，1 則未讀');
  await expectInboxes(group, poll, [d]);
  const first = storage(poll).sent;
  expect(first).toEqual([[d.id, expect.any(String)]]);

  // Retry via the poll card while D is still eligible apart from the cooldown.
  await button(center(owner.page), '關閉').click();
  const panel = card(owner.page, poll);
  await button(panel, '提醒未投票者').click();
  await confirmSend(panel, poll, 0);
  expect(storage(poll).sent).toEqual(first);
  await expectInboxes(group, poll, [d]);

  await bell(d.page).click();
  const inbox = center(d.page);
  await expect(inbox.getByText('管理員提醒', { exact: true })).toBeVisible();
  await expect(inbox.getByText('未設定截止時間')).toBeVisible();
  await inbox.getByRole('button', { name: /前往投票/ }).click();
  await expect(d.page).toHaveURL(new RegExp('section=polls#poll-' + poll.id + '$'));
  await expect(card(d.page, poll)).toBeFocused();
  await voteTogether(poll, [[d, 0]]);
  expectStoredVotes(poll, [...votes, [d, 0]]);
  await bell(d.page).click();
  await expect(inbox.getByText('目前沒有通知')).toBeVisible();
  await expectInboxes(group, poll, []);
});

test('確認送出時排除剛投票的旅伴，斷線者重連補收一次提醒', async ({ group }) => {
  const [owner, a, b, c, d] = group.members;
  const poll = await startPoll(group, '第三天的集合點');
  const row = await manage(owner, poll, 4);
  await voteTogether(poll, [[a, 0]]);
  expectStoredVotes(poll, [[a, 0]]);

  // WebKit can reconnect a socket while HTTP is still offline. Hold only D's
  // new handshake until both transports can reach the real server again.
  let reconnect!: () => void;
  const online = new Promise<void>((resolve) => {
    reconnect = resolve;
  });
  await d.page.routeWebSocket('**/ws/trips/' + group.trip, async (socket) => {
    await online;
    socket.connectToServer();
  });
  await d.page.context().setOffline(true);
  try {
    await d.page.evaluate(() => window.closeTripSocket());
    await expect(d.page.getByText(/重新連線中/)).toBeVisible();
    await expectOnline([owner.page, a.page, b.page, c.page]);
    await confirmSend(row, poll, 3);
    await expect(bell(b.page)).toHaveAccessibleName('通知中心，1 則未讀');
    await expect(bell(c.page)).toHaveAccessibleName('通知中心，1 則未讀');
    await expect(bell(d.page)).toHaveAccessibleName('通知中心');
    await expect(d.page.getByText(/重新連線中/)).toBeVisible();
  } finally {
    await d.page.context().setOffline(false);
    reconnect();
  }
  await expectOnline(group.members.map((m) => m.page));
  await expect(bell(d.page)).toHaveAccessibleName('通知中心，1 則未讀');
  await bell(d.page).click();
  await expect(center(d.page).getByText(poll.rounds[0].title)).toBeVisible();
  await expectInboxes(group, poll, [b, c, d]);
});

test('限時投票遵守通知偏好，投票與到期後移除提醒並拒絕過期發送', async ({ group }) => {
  const [owner, a, b, c, d] = group.members;
  await optOut(c);
  const title = '最後一天的行程 ' + group.trip.slice(0, 8);
  const poll: Poll = await createPoll(owner.page, group.trip, title, 20 / 3600);
  await Promise.all(
    group.members.map((m) => expect(card(m.page, poll).getByText(title)).toBeVisible()),
  );
  await expectInboxes(group, poll, [owner, a, b, d], 'deadline');
  await expect(bell(c.page)).toHaveAccessibleName('通知中心');
  await expect(bell(d.page)).toHaveAccessibleName('通知中心，1 則未讀');
  await expect(bell(a.page)).toHaveAccessibleName('通知中心，1 則未讀');
  await voteTogether(poll, [[a, 1]]);
  await expect(bell(a.page)).toHaveAccessibleName('通知中心');
  await expectInboxes(group, poll, [owner, b, d], 'deadline');

  await bell(owner.page).click();
  await button(center(owner.page), '提醒管理').click();
  await bell(b.page).click();
  const manager = center(owner.page).getByText(title);
  const reminder = center(b.page).getByText(title);
  await expect(manager).toBeVisible();
  await expect(reminder).toBeVisible();
  await expect(center(b.page).getByText('投票即將截止')).toBeVisible();
  const deadline = Date.parse(poll.rounds[0].deadline!);
  await expect(reminder).toHaveCount(0, { timeout: deadline - Date.now() + 8000 });
  expect(Date.now()).toBeGreaterThanOrEqual(deadline);
  await expect(center(b.page).getByText('目前沒有通知')).toBeVisible();
  await expect(manager).toHaveCount(0);
  await expect(center(owner.page).getByText('進行中的投票', { exact: true })).toBeVisible();
  await expect(bell(d.page)).toHaveAccessibleName('通知中心');
  await expectInboxes(group, poll, []);
  const expired = await requestReminder(owner, poll);
  expect(expired.status()).toBe(409);
  expect((await expired.json()).code).toBe('poll_closed');
});
