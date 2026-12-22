import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatusBadge } from "@/components/shared/status-badge";

describe("StatusBadge", () => {
  it("uses the shared Indonesian operational label", () => {
    render(<StatusBadge value="pending_approval" />);
    expect(screen.getByText("Menunggu persetujuan")).toBeInTheDocument();
  });

  it("renders an explicit unknown state for missing values", () => {
    render(<StatusBadge />);
    expect(screen.getByText("Belum diketahui")).toBeInTheDocument();
  });
});
