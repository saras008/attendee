# Dashboard design system

## Information priority

1. Critical alert.
2. Action queue.
3. At most four desktop KPI cards, at most three mobile KPI cards.
4. Role-relevant analytics.
5. Expandable operational and inventory detail.

## KPI cards

Each KPI must include:

- a business label;
- a value;
- a time context or denominator;
- a target when one is legitimately defined;
- a comparison only when the previous comparable period exists;
- an action link when the value can be investigated;
- an accessible definition.

Never infer a target from product convention. Use zero only for a backlog/risk
metric that is intended to be eliminated. Current attendance uses 100% as its
service target.

## Action cards

Action items must carry:

- severity in text and color;
- count;
- operational impact;
- oldest-item age;
- `current`, `snapshot`, or `period` context;
- a direct action that retains dashboard filters.

Sort by severity, then oldest item. Do not use color alone to communicate state.

## Charts

- Every chart has a title, question, date/scope explanation, and empty state.
- Prefer a tab over stacking equivalent questions.
- Use Indonesian legend names consistently.
- Do not expose client or employee identity merely to make a chart informative.
- Provide a non-visual list/table interpretation for important chart results.

## Empty and loading states

Use a distinct state for:

- no records;
- filters too narrow;
- configuration incomplete;
- access denied;
- request failure.

Every state must either explain why no action is needed or provide a recovery
action. Loading states must preserve the page hierarchy and include `aria-busy`.

## Status and color

Status must always include a text label. Shared Indonesian labels live in
`operational-copy.ts` and `StatusBadge`; do not create page-local English status
translations.

Use:

- green: completed, healthy, or current;
- amber: needs review, stale, or degraded;
- red: unavailable, critical, rejected, or open risk;
- blue: informational processing.

## Accessibility

- Keyboard order follows visual priority.
- Tabs support arrows, Home, and End.
- Active tab/panel relationships use `aria-controls` and `aria-labelledby`.
- Freshness changes announce through `role="status"`.
- Primary actions must remain visible without horizontal scrolling.
- Reduced-motion preferences disable non-essential animation.
- Focus rings must remain visible.

## Density limits

- Mobile first viewport: one action section and no more than three KPI cards.
- Desktop first viewport: one action section and no more than four primary KPIs.
- Do not repeat the same operational feed in multiple dashboard sections.
- Move technical health and detailed inventories out of the primary flow.
