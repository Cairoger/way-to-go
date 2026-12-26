'use client';

import { BellRing, Check, Send, UsersRound } from 'lucide-react';
import { useRef, useState } from 'react';
import { api } from '../lib/api';
import { errorText } from '../lib/trips';
import { Button } from './ui/button';

type Props = {
  pollId: string;
  roundId: string;
  version: number;
  eligibleCount?: number;
  onRefresh: () => void;
};

// Both entry points confirm a specific round. The server selects recipients at send time.
export function RemindVoters({ pollId, roundId, version, eligibleCount, onRefresh }: Props) {
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState<number | null>(null);
  const [error, setError] = useState('');
  const inFlight = useRef(false);

  async function send() {
    if (inFlight.current || eligibleCount === 0) return;
    inFlight.current = true;
    setSending(true);
    try {
      const { sent_count } = await api<{ sent_count: number }>(
        '/polls/' + pollId + '/remind',
        'POST',
        {
          version,
          round_id: roundId,
        },
      );
      setSent(sent_count);
      // Only the owner dashboard has counts to refresh after a successful send.
      if (eligibleCount !== undefined) onRefresh();
    } catch (e) {
      setError(errorText(e));
      onRefresh();
    } finally {
      inFlight.current = false;
      setSending(false);
      setConfirming(false);
    }
  }

  return (
    <div className="remind-voters">
      {confirming && (eligibleCount !== 0 || sending) ? (
        <>
          <p>
            {eligibleCount === undefined
              ? '向本輪尚未投票的其他旅伴送出站內提醒？'
              : '向 ' + eligibleCount + ' 位尚未投票的旅伴送出站內提醒？'}
            <small>
              送出時會重新確認投票狀態。
              {eligibleCount === undefined && '同一輪每人一小時內最多提醒一次。'}
            </small>
          </p>
          <Button className="dc-primary" disabled={sending} onClick={() => void send()}>
            <Send size={15} />
            {sending ? '傳送中…' : '確認送出'}
          </Button>
          <Button variant="outline" disabled={sending} onClick={() => setConfirming(false)}>
            取消
          </Button>
        </>
      ) : (
        <>
          {sent !== null ? (
            <span role="status">
              <Check size={16} />
              {sent ? '已通知 ' + sent + ' 位旅伴' : '目前沒有可提醒的旅伴'}
            </span>
          ) : (
            eligibleCount !== undefined && (
              <span className="notice-recipients">
                <UsersRound size={16} />
                {eligibleCount ? '可提醒 ' + eligibleCount + ' 人' : '目前沒有可提醒的旅伴'}
              </span>
            )
          )}
          <Button
            variant="outline"
            disabled={eligibleCount === 0}
            onClick={() => {
              setError('');
              setSent(null);
              setConfirming(true);
            }}
          >
            <BellRing size={16} />
            提醒未投票者
          </Button>
          {error && (
            <span role="alert" className="error-inline">
              {error}
            </span>
          )}
        </>
      )}
    </div>
  );
}
