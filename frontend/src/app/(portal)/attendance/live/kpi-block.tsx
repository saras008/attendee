"use client";

import { number, type KpiCard } from "./model";

export function KpiBlock({ cards, title, description }: { cards: KpiCard[]; title: string; description?: string }) {
  return (
    <section aria-label={title} className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
        {description && <p className="text-xs text-slate-500">{description}</p>}
      </div>
      <div className="grid grid-cols-1 items-stretch gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((card, index) => {
          const Icon = card.icon;
          return (
            <article key={card.label} className={`${index >= 3 ? "hidden sm:flex" : "flex"} h-full items-start gap-3 rounded-md border border-slate-200 bg-white p-5 shadow-sm`}>
              <div className={`flex size-10 shrink-0 items-center justify-center rounded-full ${card.iconClass}`}>
                <Icon className="size-5" aria-hidden="true" />
              </div>
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="text-sm text-slate-500">{card.label}</span>
                <span className="text-3xl font-bold tabular-nums text-slate-900">
                  {card.value == null ? "—" : typeof card.value === "number" ? number.format(card.value) : card.value}
                </span>
                <span className="text-xs text-slate-600">{card.detail}</span>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
