import { apiFetch } from "./client";

export interface UserProfile {
  id: number;
  email: string;
  full_name: string;
  is_verified: boolean;
  is_host: boolean;
  is_admin: boolean;
  preferred_locale: string;
  preferred_theme: string;
  testkit_enabled: boolean;
}

export interface CsrfInfo {
  csrf_token: string;
  testkit_enabled: boolean;
}

export interface CapturedEmail {
  id: number;
  to_email: string;
  subject: string;
  body_text: string;
  action_url: string;
  created_at: string;
}

export function fetchMe(): Promise<UserProfile> {
  return apiFetch<UserProfile>("/api/auth/me");
}

export function fetchCsrfInfo(): Promise<CsrfInfo> {
  return apiFetch<CsrfInfo>("/api/auth/csrf");
}

export function login(email: string, password: string): Promise<UserProfile> {
  return apiFetch<UserProfile>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function register(input: {
  email: string;
  password: string;
  full_name: string;
  date_of_birth: string;
}): Promise<UserProfile> {
  return apiFetch<UserProfile>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function verifyEmail(token: string): Promise<UserProfile> {
  return apiFetch<UserProfile>("/api/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export function logout(): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/api/auth/logout", { method: "POST" });
}

export function requestPasswordReset(email: string): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/api/auth/password-reset/request", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function confirmPasswordReset(
  token: string,
  newPassword: string,
): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/api/auth/password-reset/confirm", {
    method: "POST",
    body: JSON.stringify({ token, new_password: newPassword }),
  });
}

export function fetchFavourites(): Promise<number[]> {
  return apiFetch<number[]>("/api/auth/favourites");
}

export function addFavourite(cabinId: number): Promise<{ cabin_id: number; is_favourite: boolean }> {
  return apiFetch(`/api/auth/favourites/${cabinId}`, { method: "POST" });
}

export function removeFavourite(
  cabinId: number,
): Promise<{ cabin_id: number; is_favourite: boolean }> {
  return apiFetch(`/api/auth/favourites/${cabinId}`, { method: "DELETE" });
}

export function fetchMailbox(to: string, testkitToken: string): Promise<CapturedEmail[]> {
  const qs = to ? `?to=${encodeURIComponent(to)}` : "";
  return apiFetch<CapturedEmail[]>(`/api/testkit/mailbox${qs}`, {
    headers: { "X-Testkit-Token": testkitToken },
  });
}
