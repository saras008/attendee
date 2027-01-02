"use client";

import { useEffect, useRef, useState } from "react";
import type { Map as LeafletMap } from "leaflet";
import "leaflet/dist/leaflet.css";

import { markerStyle, priority, siteStatusFor } from "./site-status";

export type MapSite = {
  id: string;
  name: string;
  latitude: number | null;
  longitude: number | null;
  status: string;
  need: number;
  filled: number;
  shortfall: number;
  unavailable?: boolean;
};

type Pin = MapSite & { latitude: number; longitude: number };
export function located(site: MapSite): site is Pin {
  return site.latitude != null && site.longitude != null &&
    Math.abs(site.latitude) <= 90 && Math.abs(site.longitude) <= 180;
}

export function clusterSites(sites: MapSite[], project: (pin: Pin) => { x: number; y: number }) {
  const groups = new Map<string, Pin[]>();
  for (const site of sites.filter(located)) {
    const { x, y } = project(site);
    const key = Math.floor(x / 42) + ":" + Math.floor(y / 42);
    const group = groups.get(key) ?? [];
    group.push(site);
    groups.set(key, group);
  }
  const rank = (pin: Pin) => priority.findIndex((key) => siteStatusFor(key) === siteStatusFor(pin.status));
  return Array.from(groups.values(), (group) => group.sort((a, b) => rank(a) - rank(b)));
}

export function siteSummary(site: MapSite) {
  const label = siteStatusFor(site.status).label;
  if (site.unavailable || label === siteStatusFor("data_tidak_tersedia").label) return label;
  return label + " · " + site.filled + "/" + site.need + " terisi" +
    (site.shortfall > 0 ? " · " + site.shortfall + " kurang" : "");
}

export function SiteMap({ sites, selectedId, onSelect }: {
  sites: MapSite[];
  selectedId: string;
  onSelect: (siteId: string) => void;
}) {
  const select = useRef(onSelect);
  useEffect(() => { select.current = onSelect; }, [onSelect]);
  const element = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const bounds = useRef("");
  const [leaflet, setLeaflet] = useState<typeof import("leaflet")>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let disposed = false;
    void import("leaflet").then((lib) => {
      if (disposed || !element.current) return;
      const instance = lib.map(element.current, { scrollWheelZoom: false }).setView([-2.5, 118], 5);
      map.current = instance;
      lib.tileLayer(process.env.NEXT_PUBLIC_PATROL_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19, referrerPolicy: "strict-origin-when-cross-origin",
        attribution: process.env.NEXT_PUBLIC_PATROL_TILE_ATTRIBUTION || '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      }).on("tileerror", () => { if (!disposed) setFailed(true); }).addTo(instance);
      setLeaflet(lib);
    }).catch(() => { if (!disposed) setFailed(true); });
    return () => {
      disposed = true;
      map.current?.remove();
      map.current = null;
      bounds.current = "";
    };
  }, []);

  useEffect(() => {
    const instance = map.current;
    if (!leaflet || !instance) return;
    const pins = sites.filter(located);
    const coords = pins.map((site): [number, number] => [site.latitude, site.longitude]);
    const key = JSON.stringify(coords);
    if (bounds.current !== key) {
      bounds.current = key;
      if (coords.length === 1) instance.setView(coords[0], 13);
      else if (coords.length) instance.fitBounds(coords, { padding: [24, 24], maxZoom: 12 });
    }
    const layer = leaflet.layerGroup().addTo(instance);
    function draw() {
      if (!leaflet || !instance) return;
      layer.clearLayers();
      for (const group of clusterSites(pins, (p) => instance.project([p.latitude, p.longitude]))) {
        const top = group[0];
        const multiple = group.length > 1;
        const label = multiple ? group.length + " lokasi · " + siteStatusFor(top.status).label :
          top.name + " · " + siteSummary(top);
        const icon = document.createElement("span");
        icon.className = "grid size-8 place-items-center rounded-full border border-slate-600 text-xs font-bold shadow-md";
        Object.assign(icon.style, markerStyle(top.status));
        if (group.some((pin) => pin.id === selectedId)) icon.style.outline = "3px solid #2563eb";
        icon.textContent = multiple ? String(group.length) : siteStatusFor(top.status).marker;
        const pin = leaflet.marker([top.latitude, top.longitude], {
          title: label, alt: label, icon: leaflet.divIcon({ html: icon, className: "", iconSize: [32, 32] }),
        }).addTo(layer);
        pin.getElement()?.setAttribute("aria-label", label);
        if (!multiple) {
          pin.on("click", () => select.current(top.id));
          continue;
        }
        const list = document.createElement("div");
        for (const site of group) {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "block w-full border-b py-2 text-left hover:underline";
          button.textContent = site.name + " · " + siteSummary(site);
          button.onclick = () => select.current(site.id);
          list.append(button);
        }
        pin.bindPopup(list, { maxHeight: 165 });
      }
    }
    draw();
    instance.on("zoomend", draw);
    return () => { instance.off("zoomend", draw); layer.remove(); };
  }, [sites, selectedId, leaflet]);

  const missing = sites.filter((site) => !located(site)).length;
  return (
    <div className="space-y-3">
      <div ref={element} role="region" aria-label="Peta lokasi Ringkasan"
        className="isolate h-72 w-full rounded-[3px] border border-line bg-[#eaf0f6]" />
      {failed && <p role="status" className="text-sm text-amber-900">Peta tidak termuat lengkap. Gunakan daftar lokasi.</p>}
      {missing > 0 && <p className="text-xs text-ops-muted">{missing} lokasi tanpa koordinat tersedia di daftar.</p>}
      <ul className="flex flex-wrap gap-x-4 gap-y-2 text-[11px] text-ops-muted">
        {priority.map((key) => (
          <li key={key} className="flex items-center gap-1.5">
            <span aria-hidden="true" className="inline-flex size-5 items-center justify-center rounded-full border border-slate-500 text-[10px] font-bold"
              style={markerStyle(key)}>{siteStatusFor(key).marker}</span>
            {siteStatusFor(key).label}
          </li>
        ))}
      </ul>
    </div>
  );
}
