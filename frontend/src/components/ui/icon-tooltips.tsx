"use client";

import { autoUpdate, computePosition, flip, offset, shift } from "@floating-ui/dom";
import { useEffect } from "react";

function control(target: EventTarget | null) {
  return target instanceof Element ? target.closest<HTMLElement>("button, a[href], [role=button]") : null;
}

function labelFor(element: HTMLElement) {
  if (element.dataset.tooltip) return element.dataset.tooltip;
  if (!element.querySelector("svg") || element.title) return;
  const hidden = element.querySelector(".sr-only")?.textContent?.trim();
  // A button with visible text already explains itself.
  if (element.textContent?.trim() !== (hidden ?? "")) return;
  return element.getAttribute("aria-label") || hidden;
}

// Delegate so links, table actions and controls inside portalled dialogs share one tooltip.
export function IconTooltips() {
  useEffect(() => {
    let active: HTMLElement | null = null;
    let timer: number | undefined;
    let dispose: (() => void) | undefined;
    let keyboard = true;

    function hide() {
      window.clearTimeout(timer);
      dispose?.();
      dispose = undefined;
      active = null;
    }

    function show(element: HTMLElement | null) {
      if (!element || active === element || element.matches(":disabled") || !labelFor(element)) return;
      hide();
      active = element;
      timer = window.setTimeout(() => {
        const label = labelFor(element);
        if (!element.isConnected || !label) return hide();
        const tip = document.createElement("div");
        tip.setAttribute("role", "tooltip");
        tip.textContent = label;
        tip.className = "pointer-events-none fixed left-0 top-0 z-[9999] w-max max-w-[min(18rem,90vw)] rounded-md bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-white opacity-0 shadow-md motion-safe:transition-opacity motion-safe:duration-150";
        document.body.append(tip);
        const stop = autoUpdate(element, tip, async () => {
          const { x, y } = await computePosition(element, tip, {
            strategy: "fixed",
            placement: "top",
            middleware: [offset(8), flip(), shift({ padding: 6 })],
          });
          Object.assign(tip.style, { left: x + "px", top: y + "px", opacity: "1" });
        });
        // A refreshed table can remove the trigger without firing pointerout.
        const observer = new MutationObserver(() => {
          if (!element.isConnected || element.matches(":disabled") || labelFor(element) !== label) hide();
        });
        observer.observe(document.body, { childList: true, subtree: true });
        observer.observe(element, { attributes: true, attributeFilter: ["disabled", "aria-label", "data-tooltip"] });
        dispose = () => {
          observer.disconnect();
          stop();
          tip.remove();
        };
      }, 300);
    }

    function over(event: PointerEvent) {
      if (event.pointerType !== "touch") show(control(event.target));
    }

    function leave(event: PointerEvent | FocusEvent) {
      if (active && control(event.target) === active && control(event.relatedTarget) !== active) hide();
    }

    function focus(event: FocusEvent) {
      if (keyboard) show(control(event.target));
    }

    function key(event: KeyboardEvent) {
      keyboard = true;
      if (event.key === "Escape") hide();
    }

    function press() {
      keyboard = false;
      hide();
    }

    const controller = new AbortController();
    const options = { capture: true, signal: controller.signal };
    document.addEventListener("pointerover", over, options);
    document.addEventListener("pointerout", leave, options);
    document.addEventListener("pointerdown", press, options);
    document.addEventListener("click", hide, options);
    document.addEventListener("focusin", focus, options);
    document.addEventListener("focusout", leave, options);
    document.addEventListener("keydown", key, options);
    window.addEventListener("blur", hide, options);
    return () => {
      controller.abort();
      hide();
    };
  }, []);

  return null;
}
