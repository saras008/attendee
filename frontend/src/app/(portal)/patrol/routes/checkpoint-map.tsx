"use client";

import { useEffect, useRef, useState } from "react";
import type { Circle, Map as LeafletMap } from "leaflet";
import "leaflet/dist/leaflet.css";

type Coordinates = [number, number];

export function CheckpointMap({ latitude, longitude, radius, onSelect }: {
  latitude: string; longitude: string; radius: string; onSelect: (point: Coordinates) => void;
}) {
  const element = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const circle = useRef<Circle | null>(null);
  const select = useRef(onSelect);
  const [ready, setReady] = useState(false);
  const lat = Number(latitude);
  const lng = Number(longitude);
  const valid = Boolean(latitude.trim() && longitude.trim()) && Math.abs(lat) <= 85 && Math.abs(lng) <= 180;
  useEffect(() => { select.current = onSelect; }, [onSelect]);

  useEffect(() => {
    let disposed = false;
    void import("leaflet").then((leaflet) => {
      if (disposed || !element.current) return;
      const instance = leaflet.map(element.current, { scrollWheelZoom: false }).setView([-2.5, 118], 5);
      const url = process.env.NEXT_PUBLIC_PATROL_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
      leaflet.tileLayer(url, {
        maxZoom: 19,
        referrerPolicy: "strict-origin-when-cross-origin",
        attribution: process.env.NEXT_PUBLIC_PATROL_TILE_ATTRIBUTION || '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      }).addTo(instance);
      circle.current = leaflet.circle(instance.getCenter(), { radius: 0, interactive: false });
      instance.on("click", ({ latlng }) => select.current([latlng.lat, latlng.wrap().lng]));
      map.current = instance;
      setReady(true);
    });
    return () => {
      disposed = true;
      map.current?.remove();
      map.current = null;
      circle.current = null;
    };
  }, []);

  useEffect(() => {
    const instance = map.current;
    const area = circle.current;
    if (!ready || !instance || !area) return;
    if (!valid) {
      area.remove();
      return;
    }
    const point: Coordinates = [lat, lng];
    area.setLatLng(point).setRadius(Math.min(500, Math.max(10, Number(radius) || 50))).addTo(instance);
    if (instance.getZoom() < 12 || !instance.getBounds().contains(point)) instance.setView(point, 17);
  }, [lat, lng, radius, ready, valid]);

  return <div className="space-y-1">
    <div ref={element} role="region" aria-label="Peta pemilihan checkpoint" className="isolate h-56 w-full rounded-md border bg-slate-100" />
    <p className="text-xs text-muted-foreground">Klik peta untuk memilih posisi, atau isi koordinat di bawah.</p>
  </div>;
}
