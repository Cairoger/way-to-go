// Shared controls for real trip sockets, invitations and in-app reminders.
import { expect, type BrowserContext, type Page } from '@playwright/test';

declare global {
  interface Window {
    closeTripSocket(): void;
  }
}

export async function enableTripDisconnect(guest: BrowserContext) {
  await guest.addInitScript(() => {
    const Native = window.WebSocket;
    window.WebSocket = class extends Native {
      constructor(url: string | URL, protocols?: string | string[]) {
        super(url, protocols);
        if (url.toString().includes('/ws/trips/')) {
          window.closeTripSocket = () => this.close(4000);
        }
      }
    };
  });
}

export async function expectOnline(pages: Page[]) {
  await Promise.all(
    pages.map((p) => expect(p.getByText(pages.length + ' 人在線', { exact: false })).toBeVisible()),
  );
}

export async function post(page: Page, path: string, data: object) {
  const response = await page.request.post('/api/v1' + path, {
    headers: { 'X-Requested-With': 'WayToGo' },
    data,
  });
  await expect(response).toBeOK();
  return response.json();
}

export function createPoll(page: Page, trip: string, title: string, hours?: number) {
  return post(page, '/trips/' + trip + '/polls', {
    title,
    mode: 'single',
    kind: 'place',
    options: [{ text: '海邊' }, { text: '美術館' }],
    deadline: hours ? new Date(Date.now() + hours * 3600000).toISOString() : null,
  });
}

export const bell = (page: Page) => page.getByRole('button', { name: /^通知中心/ });
export const center = (page: Page) => page.getByRole('dialog', { name: '通知中心' });
