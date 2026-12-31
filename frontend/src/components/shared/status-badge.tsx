import { Badge, type BadgeProps } from "@/components/ui/badge";
import { operationalLabel } from "@/lib/operational-copy";

const TONES: Record<string, BadgeProps["variant"]> = {
  active: "success",
  present: "success",
  approved: "success",
  verified: "success",
  completed: "success",
  resolved: "success",
  enrolled: "success",
  ready: "success",
  pending: "warning",
  pending_review: "warning",
  pending_approval: "warning",
  captured: "warning",
  submitted: "warning",
  warning: "warning",
  late: "warning",
  partial: "warning",
  rejected: "danger",
  failed: "danger",
  rejected_attendance: "danger",
  revoked: "danger",
  open: "danger",
  inactive: "secondary",
  archived: "secondary",
  dismissed: "secondary",
  not_required: "secondary",
  cancelled: "secondary",
  processing: "info",
};

export function StatusBadge({ value, labels }: { value?: string | null; labels?: Record<string, string> }) {
  const normalized = (value ?? "unknown").toLowerCase();
  return <Badge variant={TONES[normalized] ?? "outline"}>{labels?.[normalized] ?? operationalLabel(normalized)}</Badge>;
}
