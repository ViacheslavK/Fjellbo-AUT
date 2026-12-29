import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { createQueryClient } from "../../app/App";
import { SearchPage } from "./SearchPage";

describe("SearchPage", () => {
  it("renders cabins with rating and 'New' badge and result count", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.startsWith("/api/cabins")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total_count: 2,
              next_offset: null,
              items: [
                {
                  id: 1,
                  title: "Nordic Fjord Hytte",
                  region: "Vestland",
                  municipality: "Aurland",
                  cabin_type: "fjord",
                  amenities: ["wifi", "sauna"],
                  max_guests: 4,
                  min_nights: 2,
                  base_price_cents: 12000,
                  cleaning_fee_cents: 6000,
                  instant_book: true,
                  pets_allowed: true,
                  cover_photo_url: "/cabins/cabin-1.svg",
                  rating: 4.8,
                  review_count: 5,
                  stay_total_cents: null,
                },
                {
                  id: 2,
                  title: "Brand New Lodge",
                  region: "Innlandet",
                  municipality: "Trysil",
                  cabin_type: "mountain",
                  amenities: ["wifi"],
                  max_guests: 6,
                  min_nights: 2,
                  base_price_cents: 15000,
                  cleaning_fee_cents: 5000,
                  instant_book: false,
                  pets_allowed: false,
                  cover_photo_url: "/cabins/cabin-2.svg",
                  rating: null,
                  review_count: 0,
                  stay_total_cents: null,
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(new Response(JSON.stringify({ code: "unauthenticated", message: "No" }), { status: 401 }));
    });

    render(
      <QueryClientProvider client={createQueryClient()}>
        <MemoryRouter initialEntries={["/"]}>
          <SearchPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Nordic Fjord Hytte")).toBeInTheDocument();
    expect(screen.getByText("★ 4.8")).toBeInTheDocument();
    expect(screen.getByText("Brand New Lodge")).toBeInTheDocument();
    expect(screen.getByText("New")).toBeInTheDocument();
    expect(screen.getByText("2 cabin(s) found")).toBeInTheDocument();
  });

  it("shows empty state with Clear filters button when no cabins match", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.startsWith("/api/cabins")) {
        return Promise.resolve(
          new Response(JSON.stringify({ total_count: 0, next_offset: null, items: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response("{}", { status: 401 }));
    });

    render(
      <QueryClientProvider client={createQueryClient()}>
        <MemoryRouter initialEntries={["/?q=NoSuchPlace"]}>
          <SearchPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("No cabins match your current filters.")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Clear filters" }).length).toBeGreaterThan(0);
  });
});
