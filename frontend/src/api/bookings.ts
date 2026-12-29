import { apiFetch } from "./client";

export interface QuoteResponse {
  num_nights: number;
  nights_sum_cents: number;
  length_discount_cents: number;
  applied_promo_code: string | null;
  promo_discount_cents: number;
  extras_cents: number;
  cleaning_fee_cents: number;
  service_fee_cents: number;
  total_cents: number;
  server_now: string;
}

export interface PaymentRecord {
  id: number;
  kind: string;
  status: string;
  amount_cents: number;
  card_last4: string;
  failure_code: string;
  created_at: string;
}

export interface Booking {
  id: number;
  cabin_id: number;
  cabin_title: string;
  cabin_region: string;
  cabin_instant_book: boolean;
  status: string;
  check_in: string;
  check_out: string;
  num_nights: number;
  adults: number;
  children: number;
  infants: number;
  pets: number;
  extras_sauna: boolean;
  extras_firewood: number;
  extras_breakfast: boolean;
  promo_code: string;
  locked_base_price_cents: number;
  locked_cleaning_fee_cents: number;
  nights_sum_cents: number;
  length_discount_cents: number;
  promo_discount_cents: number;
  extras_cents: number;
  service_fee_cents: number;
  total_cents: number;
  guest_name: string;
  guest_email: string;
  guest_phone: string;
  special_requests: string;
  hold_expires_at: string | null;
  confirmed_at: string | null;
  cancelled_at: string | null;
  refund_cents: number;
  payments: PaymentRecord[];
  server_now: string;
}

export interface PaymentOutcome {
  payment_id: number;
  payment_status: string;
  booking_status: string;
  requires_3ds: boolean;
  attempts_remaining: number;
  amount_cents: number;
  card_last4: string;
}

export interface CancelPreview {
  booking_id: number;
  tier: string;
  accommodation_and_extras_refund_cents: number;
  cleaning_fee_refund_cents: number;
  service_fee_refund_cents: number;
  total_refund_cents: number;
  server_now: string;
}

export function fetchQuote(payload: {
  cabin_id: number;
  check_in: string;
  check_out: string;
  adults: number;
  children: number;
  infants: number;
  pets: number;
  extras_sauna?: boolean;
  extras_firewood?: number;
  extras_breakfast?: boolean;
  promo_code?: string | null;
}): Promise<QuoteResponse> {
  return apiFetch<QuoteResponse>("/api/bookings/quote", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createHold(payload: {
  cabin_id: number;
  check_in: string;
  check_out: string;
  adults: number;
  children: number;
  infants: number;
  pets: number;
}): Promise<Booking> {
  return apiFetch<Booking>("/api/bookings/holds", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchMyBookings(): Promise<Booking[]> {
  return apiFetch<Booking[]>("/api/bookings");
}

export function fetchBooking(bookingId: number): Promise<Booking> {
  return apiFetch<Booking>(`/api/bookings/${bookingId}`);
}

export function updateHold(
  bookingId: number,
  payload: Partial<{
    extras_sauna: boolean;
    extras_firewood: number;
    extras_breakfast: boolean;
    promo_code: string | null;
    clear_promo: boolean;
    guest_name: string;
    guest_email: string;
    guest_phone: string;
    special_requests: string;
  }>,
): Promise<Booking> {
  return apiFetch<Booking>(`/api/bookings/${bookingId}/hold`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function payBooking(
  bookingId: number,
  paymentToken: string,
  idempotencyKey: string,
): Promise<PaymentOutcome> {
  return apiFetch<PaymentOutcome>(`/api/bookings/${bookingId}/pay`, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify({ payment_token: paymentToken }),
  });
}

export function verify3ds(
  bookingId: number,
  paymentId: number,
  code: string,
): Promise<PaymentOutcome> {
  return apiFetch<PaymentOutcome>(`/api/bookings/${bookingId}/3ds`, {
    method: "POST",
    body: JSON.stringify({ payment_id: paymentId, code }),
  });
}

export function fetchCancelPreview(bookingId: number): Promise<CancelPreview> {
  return apiFetch<CancelPreview>(`/api/bookings/${bookingId}/cancel-preview`);
}

export function cancelBooking(
  bookingId: number,
  confirmationText: string,
  expectedRefundCents: number,
): Promise<Booking> {
  return apiFetch<Booking>(`/api/bookings/${bookingId}/cancel`, {
    method: "POST",
    body: JSON.stringify({
      confirmation_text: confirmationText,
      expected_refund_cents: expectedRefundCents,
    }),
  });
}
