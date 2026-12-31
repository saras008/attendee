import { redirect } from "next/navigation";
import { legacyUrl } from "@/lib/workspace";

export default async function LegacyPage({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  redirect(legacyUrl("/driver/monitor", await searchParams));
}
