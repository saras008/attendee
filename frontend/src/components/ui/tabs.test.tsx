import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

describe("Tabs accessibility", () => {
  it("supports arrow-key navigation and connects tabs to panels", () => {
    render(
      <Tabs defaultValue="today">
        <TabsList>
          <TabsTrigger value="today">Hari ini</TabsTrigger>
          <TabsTrigger value="period">Periode</TabsTrigger>
        </TabsList>
        <TabsContent value="today">Snapshot</TabsContent>
        <TabsContent value="period">Tren</TabsContent>
      </Tabs>,
    );

    const today = screen.getByRole("tab", { name: "Hari ini" });
    const period = screen.getByRole("tab", { name: "Periode" });
    today.focus();
    fireEvent.keyDown(today, { key: "ArrowRight" });

    expect(period).toHaveAttribute("aria-selected", "true");
    expect(period).toHaveFocus();
    expect(period.getAttribute("aria-controls")).toBe(
      screen.getByRole("tabpanel").getAttribute("id"),
    );
  });
});
