import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { fetchMe } from "../../api/auth";
import { createHold, fetchQuote } from "../../api/bookings";
import { fetchCabinDetail } from "../../api/cabins";
import { ApiError, formatEur } from "../../api/client";
import { type FieldErrorItem, FormErrorSummary } from "../../components/FormErrorSummary";

export function CabinDetailPage() {
  const { cabinId } = useParams();
  const numericId = Number(cabinId);
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [photoIdx, setPhotoIdx] = useState(0);
  const [checkIn, setCheckIn] = useState(searchParams.get("check_in") ?? "");
  const [checkOut, setCheckOut] = useState(searchParams.get("check_out") ?? "");
  const [adults, setAdults] = useState(2);
  const [children, setChildren] = useState(0);
  const [infants, setInfants] = useState(0);
  const [pets, setPets] = useState(0);
  const [formErrors, setFormErrors] = useState<FieldErrorItem[]>([]);
  const [requestId, setRequestId] = useState<string | undefined>();

  const { data: user } = useQuery({
    queryKey: ["me"],
    queryFn: fetchMe,
    retry: false,
  });

  const {
    data: cabin,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["cabin", numericId],
    queryFn: () => fetchCabinDetail(numericId),
    enabled: Number.isFinite(numericId),
  });

  const datesValid = Boolean(checkIn && checkOut && checkOut > checkIn);

  const { data: quote, error: quoteError } = useQuery({
    queryKey: ["quote", numericId, checkIn, checkOut, adults, children, infants, pets],
    queryFn: () =>
      fetchQuote({
        cabin_id: numericId,
        check_in: checkIn,
        check_out: checkOut,
        adults,
        children,
        infants,
        pets,
      }),
    enabled: Boolean(cabin && datesValid),
    retry: false,
  });

  const holdMutation = useMutation({
    mutationFn: () =>
      createHold({
        cabin_id: numericId,
        check_in: checkIn,
        check_out: checkOut,
        adults,
        children,
        infants,
        pets,
      }),
    onSuccess: (booking) => {
      navigate(`/bookings/${booking.id}/checkout`);
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        setRequestId(err.requestId);
        setFormErrors([{ fieldId: "booking-checkin", label: "Booking", message: err.message }]);
      } else {
        setFormErrors([{ label: "Booking", message: "Could not create hold." }]);
      }
    },
  });

  if (isLoading) {
    return <p role="status">Loading cabin details...</p>;
  }

  if (isError || !cabin) {
    return (
      <div role="alert" className="rounded-lg border border-red-300 bg-red-50 p-4 text-red-900">
        <p>{error instanceof Error ? error.message : "Cabin not found."}</p>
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

  const photos = cabin.photos.length > 0 ? cabin.photos : [];
  const activePhoto = photos[photoIdx] ?? photos[0];

  const handleContinue = (e: React.FormEvent) => {
    e.preventDefault();
    setFormErrors([]);
    setRequestId(undefined);

    if (!user) {
      navigate(`/login?next=${encodeURIComponent(`/cabins/${cabin.id}`)}`);
      return;
    }
    const nextErrors: FieldErrorItem[] = [];
    if (!checkIn) {
      nextErrors.push({ fieldId: "booking-checkin", label: "Check-in", message: "Select a check-in date." });
    }
    if (!checkOut) {
      nextErrors.push({ fieldId: "booking-checkout", label: "Check-out", message: "Select a check-out date." });
    }
    if (checkIn && checkOut && checkOut <= checkIn) {
      nextErrors.push({
        fieldId: "booking-checkout",
        label: "Check-out",
        message: "Check-out must be after check-in.",
      });
    }
    if (nextErrors.length > 0) {
      setFormErrors(nextErrors);
      return;
    }
    holdMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <nav aria-label="Breadcrumb" className="text-sm text-stone-600">
        <Link to="/" className="text-teal-800 hover:underline">
          ← Back to cabins
        </Link>
      </nav>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-stone-900 sm:text-3xl">{cabin.title}</h1>
          <p className="mt-1 text-sm text-stone-600">
            {cabin.municipality}, {cabin.region} · {cabin.cabin_type} ·{" "}
            {cabin.rating !== null ? `★ ${cabin.rating.toFixed(1)} (${cabin.review_count})` : "New"}
          </p>
        </div>
        <span className="rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-900">
          {cabin.instant_book ? "Instant book" : "Request to book"}
        </span>
      </div>

      {/* Photo carousel (Section 6 UI variety checklist) */}
      {activePhoto && (
        <section aria-label="Cabin photos" className="space-y-2">
          <div className="relative overflow-hidden rounded-xl border border-stone-200 bg-stone-200">
            <img
              src={activePhoto.image_url}
              alt={activePhoto.alt_text || cabin.title}
              className="aspect-[16/9] max-h-[420px] w-full object-cover"
            />
            {photos.length > 1 && (
              <div className="absolute inset-x-3 bottom-3 flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => setPhotoIdx((idx) => (idx - 1 + photos.length) % photos.length)}
                  className="min-h-[44px] rounded-md bg-white/90 px-3 py-2 text-sm font-semibold text-stone-900 shadow hover:bg-white"
                >
                  Previous photo
                </button>
                <span className="rounded bg-stone-900/75 px-2.5 py-1 text-xs font-medium text-white">
                  {photoIdx + 1} / {photos.length}
                </span>
                <button
                  type="button"
                  onClick={() => setPhotoIdx((idx) => (idx + 1) % photos.length)}
                  className="min-h-[44px] rounded-md bg-white/90 px-3 py-2 text-sm font-semibold text-stone-900 shadow hover:bg-white"
                >
                  Next photo
                </button>
              </div>
            )}
          </div>
        </section>
      )}

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[1fr_360px]">
        <div className="space-y-6">
          <section className="rounded-lg border border-stone-200 bg-white p-5">
            <h2 className="text-lg font-semibold text-stone-900">About this cabin</h2>
            <p className="mt-2 text-sm leading-relaxed text-stone-700">
              {cabin.description_html.replace(/<[^>]+>/g, "")}
            </p>
            <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-stone-100 pt-4 text-sm sm:grid-cols-4">
              <div>
                <dt className="text-stone-500">Capacity</dt>
                <dd className="font-semibold">Up to {cabin.max_guests} guests</dd>
              </div>
              <div>
                <dt className="text-stone-500">Minimum stay</dt>
                <dd className="font-semibold">{cabin.min_nights} nights</dd>
              </div>
              <div>
                <dt className="text-stone-500">Pets</dt>
                <dd className="font-semibold">{cabin.pets_allowed ? "Allowed (max 2)" : "Not allowed"}</dd>
              </div>
              <div>
                <dt className="text-stone-500">Cleaning fee</dt>
                <dd className="font-semibold">{formatEur(cabin.cleaning_fee_cents)}</dd>
              </div>
            </dl>
          </section>

          <section className="rounded-lg border border-stone-200 bg-white p-5">
            <h2 className="text-lg font-semibold text-stone-900">Amenities</h2>
            <ul className="mt-3 flex flex-wrap gap-2">
              {cabin.amenities.map((item) => (
                <li
                  key={item}
                  className="rounded-full border border-stone-200 bg-stone-50 px-3 py-1 text-xs font-medium text-stone-800"
                >
                  {item.replace(/_/g, " ")}
                </li>
              ))}
            </ul>
          </section>

          <section className="rounded-lg border border-stone-200 bg-white p-5">
            <h2 className="text-lg font-semibold text-stone-900">
              Guest reviews ({cabin.review_count})
            </h2>
            {cabin.reviews.length === 0 ? (
              <p className="mt-2 text-sm text-stone-600">No reviews yet — be the first to stay!</p>
            ) : (
              <ul className="mt-3 space-y-4">
                {cabin.reviews.map((rev) => (
                  <li key={rev.id} className="border-b border-stone-100 pb-3 last:border-none">
                    <div className="flex items-center justify-between text-xs text-stone-600">
                      <strong className="text-stone-900">{rev.author_name}</strong>
                      <span>★ {rev.rating} / 5</span>
                    </div>
                    <p dir="auto" className="mt-1 break-words text-sm text-stone-700">
                      {rev.body}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        {/* Booking panel */}
        <aside>
          <form
            onSubmit={handleContinue}
            aria-labelledby="book-panel-title"
            noValidate
            className="space-y-4 rounded-lg border border-stone-200 bg-white p-5 shadow-xs"
          >
            <div className="flex items-baseline justify-between">
              <h2 id="book-panel-title" className="text-lg font-bold text-stone-900">
                {formatEur(cabin.base_price_cents)}{" "}
                <span className="text-sm font-normal text-stone-600">/ night</span>
              </h2>
              <span className="text-xs text-stone-500">Min {cabin.min_nights} nights</span>
            </div>

            <FormErrorSummary errors={formErrors} requestId={requestId} />

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="booking-checkin" className="block text-sm font-medium text-stone-800">
                  Check-in
                </label>
                <input
                  id="booking-checkin"
                  type="date"
                  required
                  value={checkIn}
                  onChange={(e) => setCheckIn(e.target.value)}
                  className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-2.5 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="booking-checkout" className="block text-sm font-medium text-stone-800">
                  Check-out
                </label>
                <input
                  id="booking-checkout"
                  type="date"
                  required
                  value={checkOut}
                  onChange={(e) => setCheckOut(e.target.value)}
                  className="mt-1 min-h-[44px] w-full rounded-md border border-stone-400 px-2.5 py-2 text-sm"
                />
              </div>
            </div>

            {cabin.unavailable_dates.length > 0 && (
              <details className="text-xs text-stone-600">
                <summary className="cursor-pointer font-medium text-stone-700">
                  Unavailable nights ({cabin.unavailable_dates.length})
                </summary>
                <p className="mt-1 break-words">
                  {cabin.unavailable_dates.slice(0, 20).join(", ")}
                  {cabin.unavailable_dates.length > 20 ? "…" : ""}
                </p>
              </details>
            )}

            {/* Steppers (Section 6 UI variety checklist) */}
            <fieldset className="space-y-3 border-t border-stone-100 pt-3">
              <legend className="text-sm font-semibold text-stone-900">Guests & pets</legend>

              <StepperRow
                label="Adults (18+)"
                value={adults}
                min={1}
                max={cabin.max_guests - children}
                onChange={setAdults}
              />
              <StepperRow
                label="Children (2–17)"
                value={children}
                min={0}
                max={cabin.max_guests - adults}
                onChange={setChildren}
              />
              <StepperRow
                label="Infants (under 2, free)"
                value={infants}
                min={0}
                max={2}
                onChange={setInfants}
              />
              {cabin.pets_allowed && (
                <StepperRow
                  label="Pets (€30/pet)"
                  value={pets}
                  min={0}
                  max={2}
                  onChange={setPets}
                />
              )}
            </fieldset>

            {quoteError instanceof ApiError && (
              <p role="alert" className="text-xs font-medium text-red-700">
                {quoteError.message}
              </p>
            )}

            {quote && (
              <dl className="space-y-1.5 border-t border-stone-100 pt-3 text-sm">
                <div className="flex justify-between">
                  <dt className="text-stone-600">{quote.num_nights} nights</dt>
                  <dd>{formatEur(quote.nights_sum_cents)}</dd>
                </div>
                {quote.length_discount_cents > 0 && (
                  <div className="flex justify-between text-emerald-700">
                    <dt>Length discount</dt>
                    <dd>-{formatEur(quote.length_discount_cents)}</dd>
                  </div>
                )}
                {quote.extras_cents > 0 && (
                  <div className="flex justify-between">
                    <dt className="text-stone-600">Extras</dt>
                    <dd>{formatEur(quote.extras_cents)}</dd>
                  </div>
                )}
                <div className="flex justify-between">
                  <dt className="text-stone-600">Cleaning fee</dt>
                  <dd>{formatEur(quote.cleaning_fee_cents)}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-stone-600">Service fee (8%)</dt>
                  <dd>{formatEur(quote.service_fee_cents)}</dd>
                </div>
                <div className="flex justify-between border-t border-stone-200 pt-2 text-base font-bold text-stone-900">
                  <dt>Total</dt>
                  <dd>{formatEur(quote.total_cents)}</dd>
                </div>
              </dl>
            )}

            <button
              type="submit"
              disabled={holdMutation.isPending}
              className="min-h-[48px] w-full rounded-md bg-teal-700 px-4 py-2.5 text-base font-semibold text-white hover:bg-teal-800 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            >
              {holdMutation.isPending
                ? "Reserving 15-minute hold..."
                : user
                  ? "Continue to checkout"
                  : "Log in to book"}
            </button>
          </form>
        </aside>
      </div>
    </div>
  );
}

interface StepperRowProps {
  label: string;
  value: number;
  min: number;
  max: number;
  onChange: (next: number) => void;
}

function StepperRow({ label, value, min, max, onChange }: StepperRowProps) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="text-sm text-stone-800">{label}</span>
      <div className="flex items-center gap-2">
        <button
          type="button"
          aria-label={`Decrease ${label}`}
          disabled={value <= min}
          onClick={() => onChange(Math.max(min, value - 1))}
          className="min-h-[36px] min-w-[36px] rounded border border-stone-300 text-base font-bold disabled:opacity-40"
        >
          −
        </button>
        <span className="w-6 text-center text-sm font-semibold">{value}</span>
        <button
          type="button"
          aria-label={`Increase ${label}`}
          disabled={value >= max}
          onClick={() => onChange(Math.min(max, value + 1))}
          className="min-h-[36px] min-w-[36px] rounded border border-stone-300 text-base font-bold disabled:opacity-40"
        >
          +
        </button>
      </div>
    </div>
  );
}
