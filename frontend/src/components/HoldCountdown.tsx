import { useEffect, useState } from "react";

interface HoldCountdownProps {
  holdExpiresAt: string;
  serverNow: string;
  onExpired?: () => void;
}

/** BR-BKG-05 & Section 7: Countdown timer synced to server_now (safe under X-Test-Now). */
export function HoldCountdown({ holdExpiresAt, serverNow, onExpired }: HoldCountdownProps) {
  const [remainingSeconds, setRemainingSeconds] = useState<number>(() => {
    const diffMs = new Date(holdExpiresAt).getTime() - new Date(serverNow).getTime();
    return Math.max(0, Math.floor(diffMs / 1000));
  });

  useEffect(() => {
    const baseMs = new Date(holdExpiresAt).getTime() - new Date(serverNow).getTime();
    const initial = Math.max(0, Math.floor(baseMs / 1000));
    setRemainingSeconds(initial);
    if (initial <= 0) {
      onExpired?.();
      return;
    }

    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      const elapsedSec = Math.floor((Date.now() - startedAt) / 1000);
      const next = Math.max(0, initial - elapsedSec);
      setRemainingSeconds(next);
      if (next <= 0) {
        window.clearInterval(timer);
        onExpired?.();
      }
    }, 1000);

    return () => window.clearInterval(timer);
  }, [holdExpiresAt, serverNow, onExpired]);

  const minutes = Math.floor(remainingSeconds / 60);
  const seconds = remainingSeconds % 60;
  const formatted = `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;

  return (
    <div
      role="timer"
      aria-live="off"
      className={`rounded-md border px-3 py-2 text-sm font-semibold ${
        remainingSeconds === 0
          ? "border-red-300 bg-red-50 text-red-900"
          : remainingSeconds <= 120
            ? "border-amber-300 bg-amber-50 text-amber-900"
            : "border-teal-200 bg-teal-50 text-teal-900"
      }`}
    >
      {remainingSeconds === 0 ? "Hold expired (00:00)" : `Hold expires in ${formatted}`}
    </div>
  );
}
