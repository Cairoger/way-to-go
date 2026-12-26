// Check that cancelling Google sign-in returns to the original page and allows a retry.

import { expect, test } from '@playwright/test';

test.skip(!process.env.E2E_ORIGIN, '需要指定已設定 Google 登入的測試站台');
test.use({ serviceWorkers: 'block' });

for (const entry of ['建立旅程', '側欄']) {
  test(`從${entry}取消 Google 登入後回到原頁且可以重試`, async ({ page, browserName }, info) => {
    await page.goto('/?view=examples#main');
    const origin = new URL(page.url()).origin;
    const source = origin + '/?view=examples#main';
    const heading = page.getByRole('heading', { name: '示範旅程', level: 1 });
    const open = page.getByRole('button', {
      name: entry === '建立旅程' ? '建立旅程' : /登入你的帳號/,
      exact: true,
    });
    const signIn = page.getByRole('dialog').getByRole('button', { name: '使用 Google 登入' });
    await expect(heading).toBeVisible();
    // Simulate denial at the consent page and let the real server handle the callback.
    await page.route('https://accounts.google.com/o/oauth2/v2/auth?**', async (route) => {
      const params = new URL(route.request().url()).searchParams;
      const callback = new URL(params.get('redirect_uri')!);
      expect(callback.href).toBe(origin + '/api/v1/auth/google/callback');
      const state = params.get('state');
      expect(state).toBeTruthy();
      callback.searchParams.set('state', state!);
      callback.searchParams.set('error', 'access_denied');
      // WebKit rejects synthetic 3xx responses. Navigate from the consent page
      // to the same denial URL and still verify the real callback's 303 below.
      if (browserName === 'webkit') {
        await route.fulfill({
          contentType: 'text/html',
          body: `<script>location.replace(${JSON.stringify(callback.href)})</script>`,
        });
      } else {
        await route.fulfill({ status: 302, headers: { location: callback.href }, body: '' });
      }
    });

    await open.click();
    const [start, callback] = await Promise.all([
      page.waitForResponse('**/api/v1/auth/google'),
      page.waitForResponse('**/api/v1/auth/google/callback?**'),
      signIn.click(),
    ]);
    expect(start.status()).toBe(200);
    expect(start.request().postDataJSON().return_to).toBe(
      entry === '建立旅程' ? '/?view=examples&action=create#main' : '/?view=examples#main',
    );
    const location = await callback.headerValue('location');
    const writesCookie = (await callback.headerValue('set-cookie')) !== null;
    expect(callback.status()).toBe(303);
    expect(location).toBe(origin + '/?view=examples&error=access_denied#main');
    expect(writesCookie).toBe(false);
    const alert = page.getByRole('main').getByRole('alert');
    await expect(alert).toHaveText('已取消 Google 登入。');
    const message = await alert.innerText();
    await expect(page).toHaveURL(source);
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await page.reload();
    await expect(heading).toBeVisible();
    await expect(page).toHaveURL(source);
    await expect(alert).toHaveCount(0);
    const afterReload = { url: page.url(), alerts: await alert.count() };
    await open.click();
    await expect(signIn).toBeEnabled();
    await info.attach('google-cancel', {
      contentType: 'application/json',
      body: JSON.stringify({
        entry,
        start: start.status(),
        callback: callback.status(),
        location,
        writesCookie,
        message,
        afterReload,
      }),
    });
  });
}
