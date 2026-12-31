"use client";

import { MapPin } from "lucide-react";
import dynamic from "next/dynamic";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useSession } from "@/hooks/use-session";
import type { PermissionKey } from "@/lib/api/types";

const MapFrame = dynamic(
  () =>
    Promise.resolve(function MapFrame({ latitude, longitude }: { latitude: number; longitude: number }) {
      const bbox = [
        longitude - 0.002,
        latitude - 0.0015,
        longitude + 0.002,
        latitude + 0.0015,
      ].join(",");
      const src = `https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(bbox)}&layer=mapnik&marker=${latitude}%2C${longitude}`;
      const externalUrl = `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=18/${latitude}/${longitude}`;
      return (
        <div className="overflow-hidden rounded-md border">
          <iframe
            title="Office location map"
            src={src}
            className="h-72 w-full"
            loading="lazy"
            referrerPolicy="no-referrer-when-downgrade"
          />
          <div className="flex items-center justify-between gap-2 bg-muted px-3 py-2 text-xs text-muted-foreground">
            <span>Map data © OpenStreetMap contributors.</span>
            <a
              href={externalUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-primary underline underline-offset-2"
            >
              Buka di OpenStreetMap
            </a>
          </div>
        </div>
      );
    }),
  { ssr: false, loading: () => <div className="h-72 animate-pulse rounded-md bg-muted" /> },
);

export function MapPreviewAction({
  name,
  latitude,
  longitude,
  permission = "offices.write",
}: {
  name: string;
  latitude: number;
  longitude: number;
  permission?: PermissionKey;
}) {
  const { can } = useSession();
  const [open, setOpen] = useState(false);
  if (!can(permission) || !Number.isFinite(latitude) || !Number.isFinite(longitude)) return null;
  return (
    <>
      <Button
        variant="ghost"
        size="icon"
        data-tooltip="Lihat di peta" aria-label={`Preview ${name} on map`}
        onClick={() => setOpen(true)}
      >
        <MapPin />
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{name}</DialogTitle>
            <DialogDescription>
              {latitude.toFixed(6)}, {longitude.toFixed(6)}
            </DialogDescription>
          </DialogHeader>
          <MapFrame latitude={latitude} longitude={longitude} />
        </DialogContent>
      </Dialog>
    </>
  );
}
