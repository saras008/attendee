import { CircleHelp } from "lucide-react";

import { TERM_DEFINITIONS } from "@/lib/operational-copy";
import { cn } from "@/lib/utils";

export function TermHelp({
  term,
  className,
}: {
  term: keyof typeof TERM_DEFINITIONS;
  className?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-1", className)}>
      <span>{term}</span>
      <span title={TERM_DEFINITIONS[term]} aria-label={TERM_DEFINITIONS[term]}>
        <CircleHelp className="size-3.5 text-muted-foreground" aria-hidden="true" />
      </span>
    </span>
  );
}
