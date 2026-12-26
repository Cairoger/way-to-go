// The in-app inbox combines actionable poll reminders with mentions and their push settings.
'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  Bell,
  BellRing,
  Check,
  ChevronRight,
  Clock3,
  Inbox as InboxIcon,
  MessageCircle,
  RefreshCw,
  Vote,
} from 'lucide-react';
import { api, ApiError } from '../lib/api';
import { errorText } from '../lib/trips';
import { Modal } from './ui/dialog';
import { Button } from './ui/button';
import { RemindVoters } from './RemindVoters';
import { useTripList } from './useTripList';
import './notice.css';

type Preferences = {
  mentions: boolean;
  poll_reminders: boolean;
  push: boolean;
  version: number;
  public_key: string | null;
};
type PollInfo = {
  trip_id: string;
  trip: string;
  poll_id: string;
  round_id: string;
  title: string;
  number: number;
  deadline: string | null;
};
type Notice = {
  id: string;
  trip_id: string;
  trip: string;
  read: boolean;
  created_at: string;
} & (
  | { kind: 'mention'; actor: string; comment_id: string }
  | (PollInfo & { kind: 'poll'; source: 'manual' | 'deadline' })
);
type Inbox = { preferences: Preferences; items: Notice[]; device_registered: boolean };
type ManagedPoll = PollInfo & { version: number; eligible_count: number };
type OpenTrip = (trip: string, section: 'comments' | 'polls', target: string) => void;

const time = new Intl.DateTimeFormat('zh-TW', {
  month: 'numeric',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
});

function PollSummary({ poll }: { poll: PollInfo }) {
  return (
    <>
      <b>{poll.title}</b>
      <small>
        {poll.trip} · 第 {poll.number} 輪
      </small>
      <small className="notice-deadline">
        <Clock3 size={14} />
        {poll.deadline ? (
          <time dateTime={poll.deadline}>{time.format(new Date(poll.deadline))} 截止</time>
        ) : (
          '未設定截止時間'
        )}
      </small>
    </>
  );
}

// If a displayed poll closes before the next periodic refresh, recheck the
// inbox and the owner preview together. Hidden tabs catch up on visibility.
function useReminderExpiry(entries?: (Notice | ManagedPoll)[]) {
  useEffect(() => {
    if (!entries?.length) return;
    const now = Date.now();
    let delay = Infinity;
    for (const entry of entries) {
      if (!('deadline' in entry) || !entry.deadline) continue;
      const remaining = Date.parse(entry.deadline) - now;
      if (remaining > 0) delay = Math.min(delay, remaining);
    }
    if (delay > 60000) return;
    const timer = setTimeout(() => window.dispatchEvent(new Event('waytogo-notices')), delay + 100);
    return () => clearTimeout(timer);
  }, [entries]);
}

// Fetch only while the owner is viewing the management panel.
function ManagedPolls({ revision, openTrip }: { revision: number; openTrip: OpenTrip }) {
  const [refresh, setRefresh] = useState(0);
  const [list] = useTripList<ManagedPoll>('/notifications/managed-polls', revision + refresh, true);
  useReminderExpiry(list.rows);
  const reload = () => setRefresh((v) => v + 1);
  return (
    <section className="notice-feed" aria-label="管理投票提醒">
      <div className="notice-heading">
        <b>進行中的投票</b>
        <button type="button" className="text-btn" onClick={reload}>
          <RefreshCw size={14} /> 重新整理
        </button>
      </div>
      <small>只通知開啟提醒的未投票旅伴。每人每輪一小時內最多提醒一次。</small>
      {list.error ? (
        <p className="error-inline" role="alert">
          {list.error}
        </p>
      ) : list.version < 0 ? (
        <p role="status">讀取投票中…</p>
      ) : !list.rows.length ? (
        <div className="notice-empty">
          <Vote size={24} />
          你管理的旅程目前沒有進行中的投票。
        </div>
      ) : (
        list.rows.map((poll) => (
          <article key={poll.round_id} className="managed-poll">
            <button
              className="notice-link"
              onClick={() => openTrip(poll.trip_id, 'polls', poll.poll_id)}
            >
              <span className="notice-copy">
                <PollSummary poll={poll} />
              </span>
              <ChevronRight size={17} />
            </button>
            <RemindVoters
              key={poll.version}
              pollId={poll.poll_id}
              roundId={poll.round_id}
              version={poll.version}
              eligibleCount={poll.eligible_count}
              onRefresh={reload}
            />
          </article>
        ))
      )}
    </section>
  );
}
function supported() {
  return (
    window.isSecureContext &&
    'PushManager' in window &&
    'serviceWorker' in navigator &&
    'Notification' in window
  );
}
function keyBytes(value: string) {
  return Uint8Array.from(atob(value.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
}
// Limit how long the interface waits for the browser’s push service.
async function waitForPushService<T>(request: Promise<T>) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error('瀏覽器推播服務連線逾時，請稍後重試。')), 20000);
  });
  try {
    return await Promise.race([request, timeout]);
  } finally {
    clearTimeout(timer);
  }
}
export default function NoticeCenter({
  openTrip,
  canManage,
}: {
  openTrip: OpenTrip;
  canManage: boolean;
}) {
  const [open, setOpen] = useState<'inbox' | 'manage' | null>(null),
    [data, setData] = useState<(Inbox & { revision: number }) | null>(null),
    [pendingPrefs, setPendingPrefs] = useState<Preferences | null>(null),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false),
    [device, setDevice] = useState(false);
  const serial = useRef(0);
  const targetedNotice = useRef<string | null>(null);
  useReminderExpiry(data?.items);
  // Only the latest inbox request can update the list or report an error.
  const load = useCallback(async () => {
    const id = ++serial.current;
    try {
      const result = await api<Inbox>('/notifications');
      if (id === serial.current) {
        setData({ ...result, revision: id });
        setError('');
      }
    } catch (e) {
      if (id === serial.current) setError(errorText(e));
    }
  }, []);
  // Read the notification link once and refresh the inbox when the tab becomes visible.
  useEffect(() => {
    const url = new URL(location.href);
    if (url.searchParams.has('notifications')) {
      setOpen('inbox');
      targetedNotice.current = new URLSearchParams(url.hash.slice(1)).get('notice');
      url.searchParams.delete('notifications');
      url.hash = '';
      history.replaceState(null, '', url.pathname + url.search + url.hash);
    }
    void load();
    let pending: ReturnType<typeof setTimeout> | undefined;
    // Focus, visibility and real-time updates can all arrive in the same burst.
    const reload = () => {
      if (document.visibilityState !== 'visible' || pending) return;
      pending = setTimeout(() => {
        pending = undefined;
        void load();
      }, 75);
    };
    const timer = setInterval(reload, 60000);
    window.addEventListener('focus', reload);
    document.addEventListener('visibilitychange', reload);
    window.addEventListener('waytogo-notices', reload);
    return () => {
      clearInterval(timer);
      clearTimeout(pending);
      window.removeEventListener('focus', reload);
      document.removeEventListener('visibilitychange', reload);
      window.removeEventListener('waytogo-notices', reload);
    };
  }, [load]);
  // Follow a push link only if the notification appears in the current account’s inbox.
  useEffect(() => {
    if (!data || !targetedNotice.current) return;
    const item = data.items.find((entry) => entry.id === targetedNotice.current);
    targetedNotice.current = null;
    if (!item || item.kind === 'poll') return;
    const read = item.read
      ? Promise.resolve()
      : api('/notifications/' + item.id + '/read', 'POST', {});
    void read
      .then(() => {
        setOpen(null);
        openTrip(item.trip_id, 'comments', item.comment_id);
        void load();
      })
      .catch((e) => setError(errorText(e)));
  }, [data, openTrip, load]);
  useEffect(() => {
    if (!open || !data?.preferences.public_key || !data.device_registered || !supported()) return;
    let active = true;
    navigator.serviceWorker
      .getRegistration()
      .then((r) => r?.pushManager.getSubscription())
      .then((s) => {
        if (active) setDevice(!!s);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [open, data?.preferences.public_key, data?.device_registered]);
  async function mutate(fn: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
      await fn();
      await load();
    } catch (e) {
      await load();
      setError(errorText(e));
    } finally {
      setBusy(false);
      setPendingPrefs(null);
    }
  }
  async function updatePref(
    changes: Partial<Pick<Preferences, 'mentions' | 'poll_reminders' | 'push'>>,
  ) {
    if (!data) return;
    const next = { ...data.preferences, ...changes };
    setPendingPrefs(next);
    const { mentions, poll_reminders, push, version } = next;
    const saved = await api<Preferences>('/notifications/preferences', 'PUT', {
      mentions,
      poll_reminders,
      push,
      version,
    });
    setData((previous) => previous && { ...previous, preferences: saved });
  }
  // Request permission and register this browser with the server before enabling push.
  async function enablePush() {
    if (!data?.preferences.public_key || !supported()) return;
    if ((await Notification.requestPermission()) !== 'granted')
      throw new Error('請在瀏覽器設定中允許本站顯示通知。');
    await waitForPushService(navigator.serviceWorker.register('/sw.js'));
    const registration = await waitForPushService(navigator.serviceWorker.ready);
    const key = keyBytes(data.preferences.public_key);
    const subscribe = () =>
      waitForPushService(
        registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: key,
        }),
      );
    let sub = await waitForPushService(registration.pushManager.getSubscription());
    const current = sub?.options.applicationServerKey;
    // Replace a subscription created with a different server key.
    if (sub && (!current || new Uint8Array(current).join() !== key.join())) {
      await waitForPushService(sub.unsubscribe());
      sub = null;
    }
    sub ??= await subscribe();
    try {
      await api('/notifications/device', 'PUT', { endpoint: sub.endpoint });
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== 'DEVICE_IN_USE') throw error;
      // Get a new subscription if another account already uses this endpoint.
      await waitForPushService(sub.unsubscribe());
      sub = await subscribe();
      await api('/notifications/device', 'PUT', { endpoint: sub.endpoint });
    }
    await updatePref({ push: true });
    setDevice(true);
  }
  // Turning off push pauses alerts on all devices signed in to this account.
  // Only this session's registration and this browser's subscription are removed.
  async function disablePush() {
    await updatePref({ push: false });
    await api('/notifications/device', 'DELETE');
    const reg = await navigator.serviceWorker.getRegistration();
    const sub = await reg?.pushManager.getSubscription();
    if (sub) await sub.unsubscribe();
    setDevice(false);
  }
  const managing = canManage && open === 'manage';
  const unread = data?.items.filter((n) => !n.read).length ?? 0;
  const pushEnabled = data?.preferences.push && data.device_registered && device;
  return (
    <>
      <button
        className="notice-bell icon-button"
        aria-label={unread ? '通知中心，' + unread + ' 則未讀' : '通知中心'}
        onClick={() => {
          setOpen('inbox');
          void load();
        }}
      >
        <Bell size={19} />
        {unread > 0 && <i aria-hidden="true" />}
      </button>
      {open && (
        <Modal title="通知中心" onClose={() => setOpen(null)}>
          <div className="stack notice-list">
            {canManage && (
              <div role="group" className="notice-switch" aria-label="通知中心功能">
                <button aria-pressed={!managing} onClick={() => setOpen('inbox')}>
                  <InboxIcon size={16} /> 通知紀錄 {unread > 0 && <span>{unread}</span>}
                </button>
                <button aria-pressed={managing} onClick={() => setOpen('manage')}>
                  <BellRing size={16} /> 提醒管理
                </button>
              </div>
            )}
            {error && (
              <p role="alert" className="error-inline">
                {error} <button onClick={() => void load()}>重新整理</button>
              </p>
            )}
            {!data && !error && <p role="status">讀取通知中…</p>}
            {managing && (
              <ManagedPolls
                revision={data?.revision ?? 0}
                openTrip={(id, section, target) => {
                  setOpen(null);
                  openTrip(id, section, target);
                }}
              />
            )}
            {data && !managing && (
              <>
                <section className="notice-feed" aria-label="通知紀錄">
                  {!data.items.length && (
                    <div className="notice-empty">
                      <InboxIcon size={26} />
                      <b>目前沒有通知</b>
                      <small>投票提醒和旅伴提及你的訊息會顯示在這裡。</small>
                    </div>
                  )}
                  {data.items.map((n) => (
                    <article key={n.id} className={n.read ? 'read' : 'unread'}>
                      <button
                        className="notice-link"
                        disabled={busy}
                        onClick={() =>
                          void mutate(async () => {
                            if (!n.read) await api('/notifications/' + n.id + '/read', 'POST', {});
                            setOpen(null);
                            if (n.kind === 'poll') openTrip(n.trip_id, 'polls', n.poll_id);
                            else openTrip(n.trip_id, 'comments', n.comment_id);
                          })
                        }
                      >
                        {n.kind === 'poll' ? (
                          <span className="notice-copy">
                            <span className={'notice-kind ' + n.source}>
                              {n.source === 'manual' ? (
                                <BellRing size={15} />
                              ) : (
                                <Clock3 size={15} />
                              )}
                              <span>{n.source === 'manual' ? '管理員提醒' : '投票即將截止'}</span>
                              {n.source === 'manual' && (
                                <time dateTime={n.created_at}>
                                  {time.format(new Date(n.created_at))}
                                </time>
                              )}
                            </span>
                            <PollSummary poll={n} />
                            <span className="notice-go">
                              前往投票 <ArrowRight size={14} />
                            </span>
                          </span>
                        ) : (
                          <span className="notice-copy">
                            <span className="notice-kind">
                              <MessageCircle size={15} />
                              討論提及
                            </span>
                            <b>
                              {n.actor} 在「{n.trip}」提及你
                            </b>
                            <small>{new Date(n.created_at).toLocaleString('zh-TW')}</small>
                          </span>
                        )}
                      </button>
                      {!n.read && (
                        <button
                          className="text-btn notice-read"
                          disabled={busy}
                          onClick={() =>
                            void mutate(async () => {
                              await api('/notifications/' + n.id + '/read', 'POST', {});
                            })
                          }
                        >
                          <Check size={15} />
                          標為已讀
                        </button>
                      )}
                    </article>
                  ))}
                </section>
                <fieldset className="notice-prefs">
                  <legend>通知偏好</legend>
                  <label>
                    <input
                      type="checkbox"
                      checked={
                        pendingPrefs?.poll_reminders ?? data.preferences.poll_reminders ?? true
                      }
                      disabled={busy}
                      onChange={(e) =>
                        void mutate(() => updatePref({ poll_reminders: e.target.checked }))
                      }
                    />
                    <span>
                      接收投票提醒
                      <small>尚未投票時，會在截止前 24 小時或管理員發送提醒時收到站內通知。</small>
                    </span>
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={pendingPrefs?.mentions ?? data.preferences.mentions}
                      disabled={busy}
                      onChange={(e) =>
                        void mutate(() => updatePref({ mentions: e.target.checked }))
                      }
                    />
                    接收旅伴提及通知
                  </label>
                  {data.preferences.public_key && supported() ? (
                    <>
                      <Button
                        variant="outline"
                        disabled={busy}
                        onClick={() => void mutate(pushEnabled ? disablePush : enablePush)}
                      >
                        {pushEnabled ? '關閉推播' : '啟用這台裝置的推播'}
                      </Button>
                      <small>
                        瀏覽器推播僅用於提及通知。
                        {pushEnabled && '關閉後，此帳號的所有裝置都會暫停推播。'}
                      </small>
                    </>
                  ) : (
                    <small>
                      {data.preferences.public_key
                        ? '此瀏覽器目前無法接收推播。'
                        : '此站台尚未設定瀏覽器推播。'}
                    </small>
                  )}
                </fieldset>
              </>
            )}
          </div>
        </Modal>
      )}
    </>
  );
}
