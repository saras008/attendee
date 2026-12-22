import { render, screen } from "@testing-library/react";
import { AlertTriangle } from "lucide-react";
import { describe, expect, it } from "vitest";

import { ActionQueue } from "@/components/dashboard/action-queue";
import { StatCard } from "@/components/dashboard/stat-card";

describe("dashboard accessible decisions", () => {
  it("includes KPI explanation and decision value in the accessible link name", () => {
    render(
      <StatCard
        label="Terlambat"
        value={3}
        icon={AlertTriangle}
        hint="Target 0"
        definition="Kehadiran setelah waktu mulai terjadwal."
        href="/reports?status=late"
      />,
    );

    expect(
      screen.getByRole("link", { name: /Terlambat: 3.*Target 0.*Buka detail/ }),
    ).toBeInTheDocument();
  });

  it("announces prioritized actions as an ordered list", () => {
    render(
      <ActionQueue
        asOf="2026-12-03T08:00:00Z"
        items={[
          {
            key: "open_sos",
            title: "SOS belum selesai",
            impact: "Respons segera diperlukan.",
            count: 1,
            severity: "critical",
            context: "current",
            href: "/reports",
          },
        ]}
      />,
    );

    expect(screen.getByRole("list")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
  });
});
