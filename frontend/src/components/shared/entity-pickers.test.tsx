import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DepartmentPicker, PositionPicker } from "./entity-pickers";

vi.mock("@/components/shared/entity-select", () => ({
  EntitySelect: (props: { ariaLabel: string; params?: Record<string, unknown>; valueLabel?: string }) => (
    <div data-testid="picker" data-status={String(props.params?.status)} data-value-label={props.valueLabel ?? ""}>
      {props.ariaLabel}
    </div>
  ),
}));

describe("taxonomy entity pickers", () => {
  it("offers only active departments while preserving an existing label", () => {
    render(<DepartmentPicker value="d1" valueLabel="Divisi Lama" onChange={vi.fn()} ariaLabel="Divisi" />);

    const picker = screen.getByTestId("picker");
    expect(picker.dataset.status).toBe("active");
    expect(picker.dataset.valueLabel).toBe("Divisi Lama");
  });

  it("offers only active positions", () => {
    render(<PositionPicker value="" onChange={vi.fn()} ariaLabel="Jabatan" />);

    expect(screen.getByTestId("picker").dataset.status).toBe("active");
  });
});
