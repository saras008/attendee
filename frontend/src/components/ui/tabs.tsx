"use client";

import { createContext, useContext, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

interface TabsContextValue {
  value: string;
  setValue: (value: string) => void;
}

const TabsContext = createContext<TabsContextValue | null>(null);

export function Tabs({
  defaultValue,
  value,
  onValueChange,
  children,
  className,
}: {
  defaultValue?: string;
  value?: string;
  onValueChange?: (value: string) => void;
  children: ReactNode;
  className?: string;
}) {
  const [internal, setInternal] = useState(defaultValue ?? "");
  const current = value ?? internal;
  return (
    <TabsContext.Provider
      value={{
        value: current,
        setValue: (next) => {
          setInternal(next);
          onValueChange?.(next);
        },
      }}
    >
      <div className={cn("flex flex-col gap-4", className)}>{children}</div>
    </TabsContext.Provider>
  );
}

export function TabsList({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      role="tablist"
      className={cn("flex w-full gap-1 overflow-x-auto border-b pb-px", className)}
    >
      {children}
    </div>
  );
}

export function TabsTrigger({
  value,
  children,
  className,
}: {
  value: string;
  children: ReactNode;
  className?: string;
}) {
  const context = useContext(TabsContext);
  if (!context) throw new Error("TabsTrigger must be used inside Tabs");
  const active = context.value === value;
  const panelId = `tab-panel-${value}`;
  const triggerId = `tab-trigger-${value}`;
  return (
    <button
      type="button"
      role="tab"
      id={triggerId}
      aria-controls={panelId}
      aria-selected={active}
      tabIndex={active ? 0 : -1}
      onClick={() => context.setValue(value)}
      onKeyDown={(event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const tablist = event.currentTarget.closest('[role="tablist"]');
        const triggers = Array.from(
          tablist?.querySelectorAll<HTMLButtonElement>('[role="tab"]') ?? [],
        );
        const index = triggers.indexOf(event.currentTarget);
        const nextIndex =
          event.key === "Home"
            ? 0
            : event.key === "End"
              ? triggers.length - 1
              : event.key === "ArrowRight"
                ? (index + 1) % triggers.length
                : (index - 1 + triggers.length) % triggers.length;
        triggers[nextIndex]?.focus();
        triggers[nextIndex]?.click();
      }}
      className={cn(
        "whitespace-nowrap border-b-2 border-transparent px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground",
        active && "border-primary text-foreground",
        className,
      )}
    >
      {children}
    </button>
  );
}

export function TabsContent({
  value,
  children,
  className,
}: {
  value: string;
  children: ReactNode;
  className?: string;
}) {
  const context = useContext(TabsContext);
  if (!context) throw new Error("TabsContent must be used inside Tabs");
  if (context.value !== value) return null;
  return (
    <div
      role="tabpanel"
      id={`tab-panel-${value}`}
      aria-labelledby={`tab-trigger-${value}`}
      tabIndex={0}
      className={cn("animate-fade-in focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring", className)}
    >
      {children}
    </div>
  );
}
