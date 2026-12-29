import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  type CancelPreview,
  cancelBooking,
  fetchBooking,
  fetchCancelPreview,
  fetchMyBookings,
} from "../../api/bookings";
import { ApiError, formatEur } from "../../api/client";

export function BookingsListPage() {
  const {
    data: bookings,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["my-bookings"],
    queryFn: fetchMyBookings,
    retry: false,
  });

  if (isLoading) {
    return <p role="status">Loading your bookings...</p>;
  }

  if (isError) {
    return (
      <div role="alert" className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-900">
        <p>{error instanceof Error ? error.message : "Could not load bookings."}</p>
        <button
          type="button"
          onClick={() => void refetch()}
          className="mt-2 min-h-[44px] rounded bg-red-700 px-4 py-2 text-white"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-stone-900">My bookings</h1>
      {!bookings || bookings.length === 0 ? (
        <div className="rounded-lg border border-stone-200 bg-white p-8 text-center">
          <p className="text-stone-700">You do not have any bookings yet.</p>
          <Link
            to="/"
            className="mt-4 inline-block rounded-md bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-800"
          >
            Explore cabins
          </Link>
        </div>
      ) : (
        <ul className="space-y-4">
          {bookings.map((b) => (
            <li
              key={b.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-stone-200 bg-white p-4"
            >
              <div>
                <h2 className="text-base font-semibold text-stone-900">
                  <Link to={`/bookings/${b.id}`} className="hover:underline">
                    #{b.id} — {b.cabin_title}
                  </Link>
                </h2>
                <p className="text-sm text-stone-600">
                  {b.check_in} to {b.check_out} ({b.num_nights} nights) ·{" "}
                  <strong>{formatEur(b.total_cents)}</strong>
                </p>
              </div>
              <div className="flex items-center gap-3">
                <span className="rounded-full bg-stone-100 px-3 py-1 text-xs font-semibold text-stone-800">
                  {b.status}
                </span>
                {b.status === "HOLD" ? (
                  <Link
                    to={`/bookings/${b.id}/checkout`}
                    className="min-h-[40px] rounded bg-teal-700 px-3 py-2 text-sm font-semibold text-white hover:bg-teal-800"
                  >
                    Resume checkout
                  </Link>
                ) : (
                  <Link
                    to={`/bookings/${b.id}`}
                    className="min-h-[40px] rounded border border-stone-300 px-3 py-2 text-sm font-semibold text-stone-800 hover:bg-stone-100"
                  >
                    Details
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function BookingDetailPage() {
  const { bookingId } = useParams();
  const numericId = Number(bookingId);
  const queryClient = useQueryClient();
  const cancelDialogRef = useRef<HTMLDialogElement>(null);

  const [preview, setPreview] = useState<CancelPreview | null>(null);
  const [confirmText, setConfirmText] = useState("");
  const [cancelError, setCancelError] = useState("");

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

  const previewMutation = useMutation({
    mutationFn: () => fetchCancelPreview(numericId),
    onSuccess: (data) => {
      setPreview(data);
      setConfirmText("");
      setCancelError("");
      cancelDialogRef.current?.showModal();
    },
    onError: (err) => {
      setCancelError(err instanceof Error ? err.message : "Could not load refund preview.");
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelBooking(numericId, confirmText, preview?.total_refund_cents ?? 0),
    onSuccess: async (updated) => {
      queryClient.setQueryData(["booking", numericId], updated);
      await queryClient.invalidateQueries({ queryKey: ["my-bookings"] });
      cancelDialogRef.current?.close();
    },
    onError: async (err) => {
      if (err instanceof ApiError) {
        setCancelError(err.message);
        // BR-CAN-05: If refund tier changed while dialog was open, refresh and show new amount.
        if (err.code === "refund_tier_changed") {
          try {
            const refreshed = await fetchCancelPreview(numericId);
            setPreview(refreshed);
          } catch {
            // Keep error message visible
          }
        }
      }
    },
  });

  if (isLoading) {
    return <p role="status">Loading booking...</p>;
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

  return (
    <div className="space-y-6">
      <nav aria-label="Breadcrumb" className="text-sm text-stone-600">
        <Link to="/bookings" className="text-teal-800 hover:underline">
          ← Back to my bookings
        </Link>
      </nav>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-stone-900">
            Booking #{booking.id} — {booking.cabin_title}
          </h1>
          <p className="mt-1 text-sm text-stone-600">
            {booking.check_in} to {booking.check_out} ({booking.num_nights} nights) · Status:{" "}
            <strong>{booking.status}</strong>
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <a
            href={`/api/bookings/${booking.id}/receipt`}
            target="_blank"
            rel="noopener noreferrer"
            className="min-h-[44px] rounded-md border border-stone-300 bg-white px-4 py-2.5 text-sm font-semibold text-stone-800 hover:bg-stone-100"
          >
            Printable receipt
          </a>
          {booking.status === "CONFIRMED" && (
            <button
              type="button"
              disabled={previewMutation.isPending}
              onClick={() => previewMutation.mutate()}
              className="min-h-[44px] rounded-md border border-red-300 bg-red-50 px-4 py-2.5 text-sm font-semibold text-red-900 hover:bg-red-100"
            >
              {previewMutation.isPending ? "Calculating refund..." : "Cancel booking"}
            </button>
          )}
        </div>
      </div>

      {cancelError && !cancelDialogRef.current?.open && (
        <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-900">
          {cancelError}
        </p>
      )}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <section className="rounded-lg border border-stone-200 bg-white p-5">
          <h2 className="text-lg font-semibold text-stone-900">Price breakdown</h2>
          <dl className="mt-3 space-y-2 text-sm">
            <div className="flex justify-between">
              <dt className="text-stone-600">Accommodation ({booking.num_nights} nights)</dt>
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
            <div className="flex justify-between">
              <dt className="text-stone-600">Extras</dt>
              <dd>{formatEur(booking.extras_cents)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-stone-600">Cleaning fee</dt>
              <dd>{formatEur(booking.locked_cleaning_fee_cents)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-stone-600">Service fee</dt>
              <dd>{formatEur(booking.service_fee_cents)}</dd>
            </div>
            <div className="flex justify-between border-t border-stone-200 pt-2 text-base font-bold">
              <dt>Total</dt>
              <dd>{formatEur(booking.total_cents)}</dd>
            </div>
            {booking.status === "CANCELLED" && (
              <div className="flex justify-between text-teal-800">
                <dt className="font-semibold">Refund issued</dt>
                <dd className="font-bold">{formatEur(booking.refund_cents)}</dd>
              </div>
            )}
          </dl>
        </section>

        <section className="rounded-lg border border-stone-200 bg-white p-5">
          <h2 className="text-lg font-semibold text-stone-900">Payment history</h2>
          {booking.payments.length === 0 ? (
            <p className="mt-2 text-sm text-stone-600">No payments recorded yet.</p>
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {booking.payments.map((p) => (
                <li
                  key={p.id}
                  className="flex items-center justify-between rounded border border-stone-100 bg-stone-50 px-3 py-2"
                >
                  <div>
                    <span className="font-semibold">{p.kind}</span> · {p.status}
                    {p.card_last4 && <span className="text-stone-600"> (•••• {p.card_last4})</span>}
                  </div>
                  <span className="font-semibold">{formatEur(p.amount_cents)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* F5 Cancellation modal using native <dialog> (BR-CAN-05, Modern Web Guidance) */}
      <dialog
        ref={cancelDialogRef}
        aria-labelledby="cancel-dialog-title"
        className="m-auto w-full max-w-md rounded-xl bg-white p-6 shadow-2xl"
      >
        <h1 id="cancel-dialog-title" className="text-lg font-bold text-stone-900">
          Cancel booking #{booking.id}?
        </h1>
        {preview && (
          <dl className="mt-3 space-y-1.5 rounded-lg border border-stone-200 bg-stone-50 p-3 text-sm">
            <div className="flex justify-between">
              <dt className="text-stone-600">Accommodation & extras refund</dt>
              <dd>{formatEur(preview.accommodation_and_extras_refund_cents)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-stone-600">Cleaning fee refund</dt>
              <dd>{formatEur(preview.cleaning_fee_refund_cents)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-stone-600">Service fee refund</dt>
              <dd>{formatEur(preview.service_fee_refund_cents)}</dd>
            </div>
            <div className="flex justify-between border-t border-stone-200 pt-1.5 text-base font-bold text-teal-900">
              <dt>Exact refund</dt>
              <dd>{formatEur(preview.total_refund_cents)}</dd>
            </div>
          </dl>
        )}

        {cancelError && (
          <p role="alert" className="mt-3 rounded bg-red-50 p-2.5 text-sm text-red-900">
            {cancelError}
          </p>
        )}

        <form
          className="mt-4 space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            cancelMutation.mutate();
          }}
        >
          <div>
            <label htmlFor="cancel-confirm-input" className="block text-sm font-medium text-stone-800">
              Type <strong>CANCEL</strong> to confirm
            </label>
            <input
              id="cancel-confirm-input"
              type="text"
              required
              value={confirmText}
              onChange={(e) => setConfirmText(e.target.value)}
              placeholder="CANCEL"
              className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-3 py-2 text-base"
            />
          </div>

          <div className="flex justify-end gap-2">
            {/* Modern Web Guidance: autofocus on safe action in destructive confirmation */}
            <button
              type="button"
              autoFocus
              onClick={() => cancelDialogRef.current?.close()}
              className="min-h-[44px] rounded-md border border-stone-300 px-4 py-2 text-sm font-semibold text-stone-800"
            >
              Keep booking
            </button>
            <button
              type="submit"
              disabled={cancelMutation.isPending}
              className="min-h-[44px] rounded-md bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800 disabled:opacity-50"
            >
              {cancelMutation.isPending ? "Cancelling..." : "Confirm cancellation"}
            </button>
          </div>
        </form>
      </dialog>
    </div>
  );
}
