"use client";

import { useSession } from "@/hooks/use-session";
import { SupportDesk } from "@/components/settings/support-desk";

export default function SupportPage() {
  const { session } = useSession();
  if (!session) return null;
  const actor = session.permissions.organization_id + "/" + session.permissions.user_id;
  return <SupportDesk key={actor} actor={actor} />;
}
