"use client";

import { useEffect, useRef, useState } from "react";
import type { CircleMarker, Map as LeafletMap } from "leaflet";
import "leaflet/dist/leaflet.css";

import { siteStatusFor } from "./site-status";

export type MapSite = {
  id: string;
  name: string;
  latitude: number | null;
  longitude: number | null;
  status: string;
  status_label: string;
  need: number;
  filled: number;
  shortfall: number;
};

export function SiteMap({ sites, selectedId, onSelect }: {
  sites: MapSite[];
  selectedId: string;
  onSelect: (siteId: string) => void;
}) {
  const element = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const markers = useRef<CircleMarker[]>([]);
  const select = useRef(onSelect);
  const [ready, setReady] = useState(false);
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
      map.current = instance;
      setReady(true);
    });
    return () => {
      disposed = true;
      map.current?.remove();
      map.current = null;
      markers.current = [];
    };
  }, []);

  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;
    let disposed = false;
    for (const marker of markers.current) marker.remove();
    markers.current = [];
    const coordinates: Array<[number, number]> = [];
    for (const site of sites) {
      if (site.latitude == null || site.longitude == null) continue;
      const point: [number, number] = [site.latitude, site.longitude];
      coordinates.push(point);
      const style = siteStatusFor(site.status);
      const marker = import("leaflet").then((leaflet) => {
        if (disposed || map.current !== instance) return null;
        const pin = leaflet.circleMarker(point, {
          radius: site.id === selectedId ? 10 : 8,
          color: "#FFFFFF",
          weight: 2,
          fillColor: style.color,
          fillOpacity: 1,
        }).addTo(instance);
        pin.bindPopup(
          `<strong>${site.name.replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char] ?? char)}</strong>` +
          `<br>${style.label} · ${site.filled}/${site.need} terisi` +
          (site.shortfall > 0 ? ` · ${site.shortfall} kurang` : ""),
        );
        pin.on("click", () => select.current(site.id));
        return pin;
      });
      void marker.then((pin) => { if (pin) markers.current.push(pin); });
    }
    if (coordinates.length === 1) instance.setView(coordinates[0], 13);
    else if (coordinates.length > 1) instance.fitBounds(coordinates, { padding: [24, 24], maxZoom: 12 });
    return () => { disposed = true; };
  }, [sites, selectedId, ready]);

  return (
    <div className="space-y-3">
      <div ref={element} role="region" aria-label="Peta lokasi Ringkasan"
        className="isolate h-72 w-full rounded-[3px] border border-line bg-[#eaf0f6]" />
      <ul className="flex flex-wrap gap-x-4 gap-y-2 text-[11px] text-ops-muted">
        {(["kekurangan", "perlu_perhatian", "terpenuhi", "tanpa_shift_aktif"] as const).map((key) => {
          const style = siteStatusFor(key);
          return <li key={key} className="flex items-center gap-1.5">
            <span aria-hidden="true" className="inline-flex size-4 items-center justify-center rounded-full text-[10px] font-bold text-white"
              style={{ backgroundColor: style.color }}>{style.marker}</span>
            {style.label}
          </li>;
        })}
      </ul>
    </div>
  );
}
