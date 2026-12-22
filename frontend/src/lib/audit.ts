export function humanizeAuditAction(action?: string | null) {
  if (!action) return "Unknown action";
  return action
    .replace(/[._:]+/g, " ")
    .replace(/\b\w/g, (m) => m.toUpperCase());
}

export function humanizeResourceType(type?: string | null) {
  if (!type) return "Resource";
  return type.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
}
