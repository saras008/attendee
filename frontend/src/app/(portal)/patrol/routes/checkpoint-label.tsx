"use client";

import { useEffect, useRef, useState } from "react";
import QRCode from "qrcode";
import { Button } from "@/components/ui/button";

export function CheckpointLabel({ token, name, code, printable = false }: {
  token: string; name: string; code: string; printable?: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (canvas.current) void QRCode.toCanvas(canvas.current, token, { width: 192, margin: 4 }).catch(() => {
      setError("Pratinjau QR tidak dapat dibuat.");
    });
  }, [token]);

  function print() {
    if (!canvas.current) return;
    const popup = window.open("", "_blank", "popup,width=460,height=540");
    if (!popup) {
      setError("Izinkan pop-up untuk mencetak label.");
      return;
    }
    popup.opener = null;
    popup.document.title = `Checkpoint ${code}`;
    popup.document.body.style.cssText = "font:16px system-ui;text-align:center;padding:24px";
    const title = popup.document.createElement("h1");
    title.textContent = name;
    const subtitle = popup.document.createElement("p");
    subtitle.textContent = code;
    const image = popup.document.createElement("img");
    image.alt = `QR ${code}`;
    image.width = 192;
    image.height = 192;
    image.addEventListener("load", () => popup.print(), { once: true });
    popup.document.body.append(title, subtitle, image);
    image.src = canvas.current.toDataURL();
  }

  return <figure className="grid justify-items-center gap-2 rounded-md border bg-white p-3 text-slate-900">
    <canvas ref={canvas} aria-label={`Kode QR ${code}`} />
    <figcaption className="text-center text-sm"><strong>{name || "Nama checkpoint"}</strong><br />{code}</figcaption>
    {printable && <Button type="button" variant="outline" onClick={print}>Cetak label</Button>}
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
  </figure>;
}
