import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { HoldCountdown } from "./HoldCountdown";

describe("HoldCountdown", () => {
  it("displays remaining minutes and seconds synced to serverNow", () => {
    render(
      <HoldCountdown
        serverNow="2027-03-01T10:00:00Z"
        holdExpiresAt="2027-03-01T10:15:00Z"
      />,
    );
    expect(screen.getByRole("timer")).toHaveTextContent("Hold expires in 15:00");
  });

  it("shows expired state immediately when serverNow >= holdExpiresAt", () => {
    const onExpired = vi.fn();
    render(
      <HoldCountdown
        serverNow="2027-03-01T10:15:00Z"
        holdExpiresAt="2027-03-01T10:15:00Z"
        onExpired={onExpired}
      />,
    );
    expect(screen.getByRole("timer")).toHaveTextContent("Hold expired (00:00)");
    expect(onExpired).toHaveBeenCalledTimes(1);
  });
});
