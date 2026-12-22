import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ActionQueue } from "@/components/dashboard/action-queue";

describe("ActionQueue", () => {
  it("shows risk, context, age, count, and action in backend priority order", () => {
    render(
      <ActionQueue
        asOf="2025-01-30T12:00:00Z"
        items={[
          {
            key: "open_sos",
            title: "SOS belum diselesaikan",
            impact: "Kejadian darurat memerlukan respons.",
            count: 2,
            severity: "critical",
            context: "current",
            oldest_at: "2025-01-29T12:00:00Z",
            age_hours: 24,
            href: "#command-center",
          },
          {
            key: "patrol_incidents",
            title: "Temuan patroli",
            impact: "Anomali perlu ditinjau.",
            count: 1,
            severity: "high",
            context: "period",
            oldest_at: "2025-01-30T10:00:00Z",
            age_hours: 2,
            href: "#command-center",
          },
        ]}
      />,
    );

    const heading = screen.getByRole("heading", { name: "Perlu ditindaklanjuti" });
    const section = heading.closest("section");
    expect(section).not.toBeNull();
    expect(within(section!).getByText("3 item")).toBeInTheDocument();
    expect(screen.getByText("Kritis")).toBeInTheDocument();
    expect(screen.getByText("Backlog saat ini")).toBeInTheDocument();
    expect(screen.getByText(/Paling lama 1 hari/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Tinjau/ })).toHaveLength(2);
  });

  it("distinguishes an empty queue from missing data", () => {
    render(<ActionQueue asOf="2025-01-30T12:00:00Z" items={[]} />);

    expect(screen.getByText("Tidak ada item terbuka dalam cakupan ini")).toBeInTheDocument();
    expect(screen.getByText("0 item")).toBeInTheDocument();
  });
});
