"use client";

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";

export type FeatureFlags = {
  biometric_enabled: boolean;
  attendance_evidence_enabled: boolean;
  preview_pages_enabled: boolean;
  image_compression_enabled: boolean;
};

export function useFeatureFlags() {
  return useQuery({
    queryKey: ["config", "flags"],
    queryFn: () => api.get<FeatureFlags>(endpoints.config.flags),
    staleTime: 60_000,
  });
}
