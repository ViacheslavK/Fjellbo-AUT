import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "../components/Layout";
import {
  DevMailboxPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
  VerifyEmailPage,
} from "../features/auth/AuthPages";
import { BookingDetailPage, BookingsListPage } from "../features/bookings/BookingsPage";
import { CheckoutPage } from "../features/bookings/CheckoutPage";
import { CabinDetailPage } from "../features/cabins/CabinDetailPage";
import { SearchPage } from "../features/search/SearchPage";

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
      },
    },
  });
}

const defaultQueryClient = createQueryClient();

export function App() {
  return (
    <QueryClientProvider client={defaultQueryClient}>
      <BrowserRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<SearchPage />} />
            <Route path="/cabins/:cabinId" element={<CabinDetailPage />} />
            <Route path="/bookings" element={<BookingsListPage />} />
            <Route path="/bookings/:bookingId" element={<BookingDetailPage />} />
            <Route path="/bookings/:bookingId/checkout" element={<CheckoutPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/dev/mailbox" element={<DevMailboxPage />} />
            <Route path="*" element={<SearchPage />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
