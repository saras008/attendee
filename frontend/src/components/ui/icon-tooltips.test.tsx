import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { IconTooltips } from "./icon-tooltips";

afterEach(() => { vi.useRealTimers(); });

it("delays hover, ignores visible text and cancels when leaving", () => {
  vi.useFakeTimers();
  render(<><IconTooltips />
    <button aria-label="Cari"><svg /></button>
    <button aria-label="Kelola peran"><svg />Kelola peran</button>
  </>);
  const icon = screen.getByLabelText("Cari");
  fireEvent.pointerOver(icon);
  vi.advanceTimersByTime(299);
  expect(screen.queryByRole("tooltip")).toBeNull();
  vi.advanceTimersByTime(1);
  expect(screen.getByRole("tooltip")).toHaveTextContent("Cari");
  fireEvent.pointerOut(icon);
  fireEvent.pointerOver(screen.getByText("Kelola peran"));
  vi.advanceTimersByTime(300);
  expect(screen.queryByRole("tooltip")).toBeNull();
});

it("supports keyboard navigation and leaves touch activation alone", () => {
  vi.useFakeTimers();
  const click = vi.fn();
  render(<><IconTooltips /><button aria-label="Hapus" data-tooltip="Hapus akun" onClick={click}><svg /></button></>);
  const button = screen.getByRole("button");
  fireEvent.keyDown(document, { key: "Tab" });
  button.focus();
  vi.advanceTimersByTime(300);
  expect(screen.getByRole("tooltip")).toHaveTextContent("Hapus akun");
  fireEvent.keyDown(button, { key: "Escape" });
  expect(screen.queryByRole("tooltip")).toBeNull();
  button.blur();
  fireEvent.pointerOver(button, { pointerType: "touch" });
  fireEvent.pointerDown(button, { pointerType: "touch" });
  button.focus();
  vi.advanceTimersByTime(300);
  expect(screen.queryByRole("tooltip")).toBeNull();
  fireEvent.click(button);
  expect(click).toHaveBeenCalledTimes(1);
});

it("clears the tooltip when a refresh removes its trigger", async () => {
  vi.useFakeTimers();
  const view = render(<><IconTooltips /><button aria-label="Cari"><svg /></button></>);
  fireEvent.pointerOver(screen.getByRole("button"));
  vi.advanceTimersByTime(300);
  expect(screen.getByRole("tooltip")).toHaveTextContent("Cari");
  view.rerender(<IconTooltips />);
  await Promise.resolve();
  expect(screen.queryByRole("tooltip")).toBeNull();
});
