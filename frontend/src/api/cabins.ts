import { apiFetch } from "./client";

export interface CabinCard {
  id: number;
  title: string;
  region: string;
  municipality: string;
  cabin_type: string;
  amenities: string[];
  max_guests: number;
  min_nights: number;
  base_price_cents: number;
  cleaning_fee_cents: number;
  instant_book: boolean;
  pets_allowed: boolean;
  cover_photo_url: string;
  rating: number | null;
  review_count: number;
  stay_total_cents: number | null;
}

export interface CabinSearchResponse {
  items: CabinCard[];
  total_count: number;
  next_offset: number | null;
}

export interface CabinPhoto {
  id: number;
  image_url: string;
  alt_text: string;
  position: number;
}

export interface CabinReview {
  id: number;
  author_name: string;
  rating: number;
  body: string;
  created_at: string;
}

export interface CabinDetail {
  id: number;
  host_id: number;
  title: string;
  description_html: string;
  region: string;
  municipality: string;
  cabin_type: string;
  amenities: string[];
  max_guests: number;
  min_nights: number;
  base_price_cents: number;
  cleaning_fee_cents: number;
  instant_book: boolean;
  pets_allowed: boolean;
  photos: CabinPhoto[];
  rating: number | null;
  review_count: number;
  unavailable_dates: string[];
  reviews: CabinReview[];
}

export function searchCabins(params: URLSearchParams): Promise<CabinSearchResponse> {
  const qs = params.toString();
  return apiFetch<CabinSearchResponse>(`/api/cabins${qs ? `?${qs}` : ""}`);
}

export function fetchSuggestions(q: string): Promise<string[]> {
  return apiFetch<string[]>(`/api/cabins/suggestions?q=${encodeURIComponent(q)}`);
}

export function fetchCabinDetail(cabinId: number): Promise<CabinDetail> {
  return apiFetch<CabinDetail>(`/api/cabins/${cabinId}`);
}
