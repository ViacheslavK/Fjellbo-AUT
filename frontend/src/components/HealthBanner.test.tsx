import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createQueryClient } from "../app/App";
import { HealthBanner } from "./HealthBanner";

describe("HealthBanner", () => {
  it("renders status, version, and database engine on success", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({ status: "ok", version: "0.1.0", db_engine: "sqlite" }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    render(
      <QueryClientProvider client={createQueryClient()}>
        <HealthBanner />
      </QueryClientProvider>,
    );

    expect(await screen.findByText("ok")).toBeInTheDocument();
    expect(screen.getByText("0.1.0")).toBeInTheDocument();
    expect(screen.getByText("sqlite")).toBeInTheDocument();
  });

  it("renders retryable error state when backend fails", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response("Service Unavailable", { status: 503 }),
    );

    render(
      <QueryClientProvider client={createQueryClient()}>
        <HealthBanner />
      </QueryClientProvider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 503");
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});
