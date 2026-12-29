import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { HomePage } from "../features/home/HomePage";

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
        <div className="min-h-screen bg-stone-50 text-stone-900">
          <header className="border-b border-stone-200 bg-white">
            <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-4">
              <a href="/" className="text-xl font-bold tracking-tight text-stone-900">
                Fjellbo
              </a>
              <span className="text-xs font-medium uppercase tracking-wider text-stone-500">
                Scandinavian Cabins
              </span>
            </div>
          </header>
          <main className="mx-auto max-w-5xl px-4 py-8">
            <Routes>
              <Route path="*" element={<HomePage />} />
            </Routes>
          </main>
        </div>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
