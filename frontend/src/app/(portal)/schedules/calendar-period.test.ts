import { describe, expect, it } from "vitest";
import { calendarDates, monday, shiftPeriod } from "./calendar-period";

describe("calendar periods", () => {
  it("stays on civil dates through leap years, week boundaries and year changes", () => {
    expect(calendarDates("2028-02-18", "month").at(-1)).toBe("2028-02-29");
    expect(shiftPeriod("2026-12-31", "month", 1)).toBe("2027-01-01");
    expect(shiftPeriod("2027-01-01", "day", -1)).toBe("2026-12-31");
    expect(monday("2027-01-03")).toBe("2026-12-28");
    expect(calendarDates("2027-01-01", "week")).toHaveLength(7);
    expect(calendarDates("2027-01-01", "day")).toEqual(["2027-01-01"]);
  });
});
