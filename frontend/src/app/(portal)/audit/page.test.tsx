import { describe, expect, it } from "vitest";

import { formatAuditValue, formatField } from "./format-audit";

describe("audit detail formatting", () => {
  it("uses readable labels for patrol fields and reasons", () => {
    expect(formatField("checkpoint_id")).toBe("Checkpoint");
    expect(formatAuditValue("access_blocked")).toBe("Akses lokasi terhalang");
  });

  it("resolves technical UUID references when labels are supplied", () => {
    const id = "d6a72535-426b-4848-a52e-bf126f37d7c3";
    expect(formatAuditValue(id, { [id]: "Lobby Utama (LOBBY-01)" })).toBe(
      "Lobby Utama (LOBBY-01)",
    );
  });
});
