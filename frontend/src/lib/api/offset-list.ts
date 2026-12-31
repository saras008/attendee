import { api } from "./client";

export async function fetchOffsetList<T extends { id: string }>(
  path: string, params: Record<string, unknown> = {},
): Promise<T[]> {
  const limit = 200;
  const rows = new Map<string, T>();
  for (let offset = 0; ; offset += limit) {
    const items = await api.get<T[]>(path, { params: { ...params, limit, offset } });
    const previous = rows.size;
    for (const item of items) rows.set(item.id, item);
    if (items.length < limit || rows.size === previous) return [...rows.values()];
  }
}
