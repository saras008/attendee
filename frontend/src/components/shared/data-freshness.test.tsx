import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DataFreshness } from "@/components/shared/data-freshness";

describe("DataFreshness", () => {
  it("labels stale data instead of presenting it as current", () => {
    render(
      <DataFreshness
        generatedAt="2025-01-30T12:00:00Z"
        updatedAt={Date.now() - 120_000}
        staleAfterMs={60_000}
      />,
    );

    expect(screen.getByText("Data mungkin tertinggal")).toBeInTheDocument();
  });

  it("labels refresh failures even when previous data exists", () => {
    render(
      <DataFreshness
        generatedAt="2025-01-30T12:00:00Z"
        updatedAt={Date.now()}
        isError
      />,
    );

    expect(screen.getByText("Gagal diperbarui")).toBeInTheDocument();
  });
});
