import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { fetchBooking, payBooking, updateHold, verify3ds } from "../../api/bookings";
import { ApiError, formatEur } from "../../api/client";
import { type FieldErrorItem, FormErrorSummary } from "../../components/FormErrorSummary";
import { HoldCountdown } from "../../components/HoldCountdown";

interface CardTokenMessage {
  type: "fjellbo:card-token";
  token: string;
  card_last4: string;
  requires_3ds: boolean;
}

export function CheckoutPage() {
  const { bookingId } = useParams();
  const numericId = Number(bookingId);
  const queryClient = useQueryClient();

  const {
    data: booking,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["booking", numericId],
    queryFn: () => fetchBooking(numericId),
    enabled: Number.isFinite(numericId),
    retry: false,
  });

  const [promoInput, setPromoInput] = useState("");
  const [guestName, setGuestName] = useState("");
  const [guestEmail, setGuestEmail] = useState("");
  const [guestPhone, setGuestPhone] = useState("");
  const [specialRequests, setSpecialRequests] = useState("");
  const [initialized, setInitialized] = useState(false);

  const [cardToken, setCardToken] = useState<string>("");
  const [cardLast4, setCardLast4] = useState<string>("");
  const [errors, setErrors] = useState<FieldErrorItem[]>([]);
  const [requestId, setRequestId] = useState<string | undefined>();
  const [statusNotice, setStatusNotice] = useState<string>("");

  // 3-D Secure dialog state (BR-PAY-02)
  const threeDsDialogRef = useRef<HTMLDialogElement>(null);
  const [pendingPaymentId, setPendingPaymentId] = useState<number | null>(null);
  const [threeDsCode, setThreeDsCode] = useState("");
  const [threeDsError, setThreeDsError] = useState("");

  // BR-BKG-09: Restore guest details and promo when returning within the hold.
  useEffect(() => {
    if (booking && !initialized) {
      setPromoInput(booking.promo_code);
      setGuestName(booking.guest_name);
      setGuestEmail(booking.guest_email);
      setGuestPhone(booking.guest_phone);
      setSpecialRequests(booking.special_requests);
      setInitialized(true);
    }
  }, [booking, initialized]);

  // BR-PAY-01: Listen for tokenized card message from the isolated payment iframe.
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (event.origin !== window.location.origin) return;
      const data = event.data as Partial<CardTokenMessage> | null;
      if (data?.type === "fjellbo:card-token" && typeof data.token === "string") {
        setCardToken(data.token);
        setCardLast4(data.card_last4 ?? "");
        setErrors([]);
        setStatusNotice(`Card ending in ${data.card_last4 ?? "****"} tokenized and ready to pay.`);
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);

  const updateMutation = useMutation({
    mutationFn: (payload: Parameters<typeof updateHold>[1]) => updateHold(numericId, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["booking", numericId], updated);
      setErrors([]);
      setStatusNotice("Booking details updated.");
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        setRequestId(err.requestId);
        setErrors([{ label: "Update", message: err.message }]);
      }
    },
  });

  const payMutation = useMutation({
    mutationFn: async () => {
      // Save guest details first so they persist on reload (BR-BKG-09).
      await updateHold(numericId, {
        guest_name: guestName,
        guest_email: guestEmail,
        guest_phone: guestPhone,
        special_requests: specialRequests,
      });
      const idempotencyKey = `pay-${numericId}-${crypto.randomUUID()}`;
      return payBooking(numericId, cardToken, idempotencyKey);
    },
    onSuccess: async (outcome) => {
      setErrors([]);
      if (outcome.requires_3ds) {
        setPendingPaymentId(outcome.payment_id);
        setThreeDsCode("");
        setThreeDsError("");
        threeDsDialogRef.current?.showModal();
        return;
      }
      await queryClient.invalidateQueries({ queryKey: ["booking", numericId] });
      setCardToken("");
      setCardLast4("");
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        setRequestId(err.requestId);
        setErrors([{ label: "Payment", message: err.message }]);
        // Clear used token so user enters/re-tokenizes a card for retry (BR-PAY-03).
        setCardToken("");
        setCardLast4("");
        void refetch();
      }
    },
  });

  const threeDsMutation = useMutation({
    mutationFn: () => verify3ds(numericId, pendingPaymentId ?? 0, threeDsCode),
    onSuccess: async () => {
      threeDsDialogRef.current?.close();
      setPendingPaymentId(null);
      setCardToken("");
      setCardLast4("");
      await queryClient.invalidateQueries({ queryKey: ["booking", numericId] });
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        setThreeDsError(err.message);
        if (err.status === 402 || err.status === 409) {
          threeDsDialogRef.current?.close();
          setPendingPaymentId(null);
          setCardToken("");
          setCardLast4("");
          setErrors([{ label: "3-D Secure", message: err.message }]);
          void refetch();
        }
      }
    },
  });

  if (isLoading) {
    return <p role="status">Loading checkout...</p>;
  }

  if (isError || !booking) {
    return (
      <div role="alert" className="rounded-lg border border-red-300 bg-red-50 p-4 text-red-900">
        <p>{error instanceof Error ? error.message : "Booking not found."}</p>
        <button
          type="button"
          onClick={() => void refetch()}
          className="mt-2 min-h-[44px] rounded bg-red-700 px-4 py-2 text-sm text-white"
        >
          Retry
        </button>
      </div>
    );
  }

  if (booking.status === "CONFIRMED" || booking.status === "REQUESTED") {
    return (
      <section className="mx-auto max-w-2xl space-y-4 rounded-xl border border-emerald-200 bg-white p-6">
        <h1 className="text-2xl font-bold text-emerald-900">
          {booking.status === "CONFIRMED" ? "Booking confirmed!" : "Booking request sent!"}
        </h1>
        <p className="text-sm text-stone-700">
          Booking <strong>#{booking.id}</strong> for <strong>{booking.cabin_title}</strong> (
          {booking.check_in} to {booking.check_out}, {booking.num_nights} nights) — Total{" "}
          <strong>{formatEur(booking.total_cents)}</strong>.
        </p>
        <div className="flex flex-wrap gap-3 pt-2">
          <Link
            to={`/bookings/${booking.id}`}
            className="min-h-[44px] rounded-md bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-800"
          >
            View booking details
          </Link>
          <a
            href={`/api/bookings/${booking.id}/receipt`}
            target="_blank"
            rel="noopener noreferrer"
            className="min-h-[44px] rounded-md border border-stone-300 bg-white px-4 py-2.5 text-sm font-semibold text-stone-800 hover:bg-stone-100"
          >
            Open printable receipt (new tab)
          </a>
        </div>
      </section>
    );
  }

  const isHoldActive = booking.status === "HOLD";

  const handlePaySubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const nextErrors: FieldErrorItem[] = [];
    if (!guestName.trim()) {
      nextErrors.push({ fieldId: "guest-name", label: "Full name", message: "Enter guest full name." });
    }
    if (!guestEmail.trim()) {
      nextErrors.push({ fieldId: "guest-email", label: "Email", message: "Enter guest email." });
    }
    if (!cardToken) {
      nextErrors.push({
        label: "Payment card",
        message: "Confirm your test card inside the payment form above before paying.",
      });
    }
    if (nextErrors.length > 0) {
      setErrors(nextErrors);
      return;
    }
    payMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-stone-900">Checkout — {booking.cabin_title}</h1>
          <p className="text-sm text-stone-600">
            {booking.check_in} to {booking.check_out} ({booking.num_nights} nights)
          </p>
        </div>
        {isHoldActive && booking.hold_expires_at && (
          <HoldCountdown
            holdExpiresAt={booking.hold_expires_at}
            serverNow={booking.server_now}
            onExpired={() => void refetch()}
          />
        )}
      </div>

      {!isHoldActive && (
        <div role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
          <p className="font-semibold">This hold is no longer active (status: {booking.status}).</p>
          <Link to={`/cabins/${booking.cabin_id}`} className="mt-2 inline-block font-semibold underline">
            Return to cabin and pick dates again
          </Link>
        </div>
      )}

      <FormErrorSummary errors={errors} requestId={requestId} />
      {statusNotice && (
        <p role="status" className="rounded-md border border-teal-200 bg-teal-50 px-3 py-2 text-sm text-teal-900">
          {statusNotice}
        </p>
      )}

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          {/* Step 1: Extras & Promo (BR-PRC-03, BR-PRC-04, BR-PRC-07) */}
          <section className="space-y-4 rounded-lg border border-stone-200 bg-white p-5">
            <h2 className="text-lg font-semibold text-stone-900">1. Extras & promo code</h2>
            <div className="space-y-3">
              <label className="flex items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  disabled={!isHoldActive || updateMutation.isPending}
                  checked={booking.extras_sauna}
                  onChange={(e) => updateMutation.mutate({ extras_sauna: e.target.checked })}
                  className="h-4 w-4 accent-teal-700"
                />
                Wood-fired sauna (€25.00 / stay)
              </label>

              <label className="flex items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  disabled={!isHoldActive || updateMutation.isPending}
                  checked={booking.extras_breakfast}
                  onChange={(e) => updateMutation.mutate({ extras_breakfast: e.target.checked })}
                  className="h-4 w-4 accent-teal-700"
                />
                Nordic breakfast (€14.00 / guest / night)
              </label>

              <div className="flex items-center gap-3">
                <label htmlFor="extras-firewood" className="text-sm text-stone-800">
                  Firewood bundles (€12.00 each, 0–10)
                </label>
                <input
                  id="extras-firewood"
                  type="number"
                  min={0}
                  max={10}
                  disabled={!isHoldActive || updateMutation.isPending}
                  value={booking.extras_firewood}
                  onChange={(e) =>
                    updateMutation.mutate({ extras_firewood: Math.max(0, Math.min(10, Number(e.target.value))) })
                  }
                  className="min-h-[40px] w-20 rounded border border-stone-400 px-2 text-sm"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-end gap-2 border-t border-stone-100 pt-3">
              <div className="flex-1">
                <label htmlFor="promo-code" className="block text-sm font-medium text-stone-800">
                  Promo code (e.g. WELCOME10 or FJELL50)
                </label>
                <input
                  id="promo-code"
                  type="text"
                  disabled={!isHoldActive}
                  value={promoInput}
                  onChange={(e) => setPromoInput(e.target.value)}
                  className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-sm"
                />
              </div>
              <button
                type="button"
                disabled={!isHoldActive || updateMutation.isPending}
                onClick={() =>
                  updateMutation.mutate(
                    promoInput.trim() ? { promo_code: promoInput.trim() } : { clear_promo: true },
                  )
                }
                className="min-h-[44px] rounded-md border border-teal-700 px-4 py-2 text-sm font-semibold text-teal-800 hover:bg-teal-50 disabled:opacity-50"
              >
                Apply promo
              </button>
            </div>
          </section>

          {/* Step 2: Guest details (BR-BKG-09) */}
          <section className="space-y-4 rounded-lg border border-stone-200 bg-white p-5">
            <h2 className="text-lg font-semibold text-stone-900">2. Guest details</h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="guest-name" className="block text-sm font-medium text-stone-800">
                  Full name *
                </label>
                <input
                  id="guest-name"
                  type="text"
                  autoComplete="name"
                  required
                  disabled={!isHoldActive}
                  value={guestName}
                  onChange={(e) => setGuestName(e.target.value)}
                  onBlur={() => isHoldActive && updateMutation.mutate({ guest_name: guestName })}
                  className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
                />
              </div>
              <div>
                <label htmlFor="guest-email" className="block text-sm font-medium text-stone-800">
                  Email *
                </label>
                <input
                  id="guest-email"
                  type="email"
                  autoComplete="email"
                  required
                  disabled={!isHoldActive}
                  value={guestEmail}
                  onChange={(e) => setGuestEmail(e.target.value)}
                  onBlur={() => isHoldActive && updateMutation.mutate({ guest_email: guestEmail })}
                  className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
                />
              </div>
              <div>
                <label htmlFor="guest-phone" className="block text-sm font-medium text-stone-800">
                  Phone
                </label>
                <input
                  id="guest-phone"
                  type="tel"
                  autoComplete="tel"
                  disabled={!isHoldActive}
                  value={guestPhone}
                  onChange={(e) => setGuestPhone(e.target.value)}
                  onBlur={() => isHoldActive && updateMutation.mutate({ guest_phone: guestPhone })}
                  className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
                />
              </div>
              <div>
                <label htmlFor="special-requests" className="block text-sm font-medium text-stone-800">
                  Special requests
                </label>
                <input
                  id="special-requests"
                  type="text"
                  disabled={!isHoldActive}
                  value={specialRequests}
                  onChange={(e) => setSpecialRequests(e.target.value)}
                  onBlur={() =>
                    isHoldActive && updateMutation.mutate({ special_requests: specialRequests })
                  }
                  className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
                />
              </div>
            </div>
          </section>

          {/* Step 3: Isolated Payment Iframe (BR-PAY-01) */}
          <section className="space-y-4 rounded-lg border border-stone-200 bg-white p-5">
            <h2 className="text-lg font-semibold text-stone-900">3. Payment</h2>
            <iframe
              title="Test payment card form"
              src="/payments/card-frame"
              className="h-80 w-full rounded-md border border-stone-300"
            />

            <form onSubmit={handlePaySubmit} noValidate>
              {cardLast4 && (
                <p className="mb-3 text-sm font-medium text-emerald-800">
                  Ready to pay with card ending in •••• {cardLast4}
                </p>
              )}
              <button
                type="submit"
                disabled={!isHoldActive || payMutation.isPending}
                className="min-h-[48px] w-full rounded-md bg-teal-700 px-5 py-3 text-base font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
              >
                {payMutation.isPending
                  ? "Processing payment..."
                  : `Pay ${formatEur(booking.total_cents)}`}
              </button>
            </form>
          </section>
        </div>

        {/* Locked price summary */}
        <aside className="h-fit rounded-lg border border-stone-200 bg-white p-5">
          <h2 className="text-lg font-semibold text-stone-900">Price summary</h2>
          <dl className="mt-4 space-y-2 text-sm">
            <div className="flex justify-between">
              <dt className="text-stone-600">{booking.num_nights} nights</dt>
              <dd>{formatEur(booking.nights_sum_cents)}</dd>
            </div>
            {booking.length_discount_cents > 0 && (
              <div className="flex justify-between text-emerald-700">
                <dt>Length discount</dt>
                <dd>-{formatEur(booking.length_discount_cents)}</dd>
              </div>
            )}
            {booking.promo_discount_cents > 0 && (
              <div className="flex justify-between text-emerald-700">
                <dt>Promo ({booking.promo_code})</dt>
                <dd>-{formatEur(booking.promo_discount_cents)}</dd>
              </div>
            )}
            {booking.extras_cents > 0 && (
              <div className="flex justify-between">
                <dt className="text-stone-600">Extras</dt>
                <dd>{formatEur(booking.extras_cents)}</dd>
              </div>
            )}
            <div className="flex justify-between">
              <dt className="text-stone-600">Cleaning fee</dt>
              <dd>{formatEur(booking.locked_cleaning_fee_cents)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-stone-600">Service fee (8%)</dt>
              <dd>{formatEur(booking.service_fee_cents)}</dd>
            </div>
            <div className="flex justify-between border-t border-stone-200 pt-2 text-base font-bold">
              <dt>Total</dt>
              <dd>{formatEur(booking.total_cents)}</dd>
            </div>
          </dl>
        </aside>
      </div>

      {/* Native <dialog> for 3-D Secure challenge (BR-PAY-02, Modern Web Guidance) */}
      <dialog
        ref={threeDsDialogRef}
        aria-labelledby="threeds-title"
        className="m-auto w-full max-w-md rounded-xl bg-white p-6 shadow-2xl"
      >
        <h1 id="threeds-title" className="text-lg font-bold text-stone-900">
          3-D Secure verification
        </h1>
        <p className="mt-1 text-sm text-stone-600">
          Enter the 6-digit test verification code (<code>123456</code>).
        </p>
        {threeDsError && (
          <p role="alert" className="mt-3 rounded bg-red-50 p-2 text-sm text-red-800">
            {threeDsError}
          </p>
        )}
        <form
          className="mt-4 space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            threeDsMutation.mutate();
          }}
        >
          <div>
            <label htmlFor="threeds-code" className="block text-sm font-medium text-stone-800">
              Verification code
            </label>
            <input
              id="threeds-code"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              required
              autoFocus
              value={threeDsCode}
              onChange={(e) => setThreeDsCode(e.target.value)}
              className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base tracking-widest"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => threeDsDialogRef.current?.close()}
              className="min-h-[44px] rounded-md border border-stone-300 px-4 py-2 text-sm font-medium"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={threeDsMutation.isPending}
              className="min-h-[44px] rounded-md bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
            >
              {threeDsMutation.isPending ? "Verifying..." : "Verify & pay"}
            </button>
          </div>
        </form>
      </dialog>
    </div>
  );
}
