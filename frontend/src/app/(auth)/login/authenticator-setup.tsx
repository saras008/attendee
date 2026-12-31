import Image from "next/image";
import { useEffect, useState } from "react";

export function AuthenticatorSetup({ email, secret }: { email: string; secret: string }) {
  const [qr, setQr] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const issuer = encodeURIComponent("Smart Attendance");
    const uri = `otpauth://totp/${issuer}:${encodeURIComponent(email)}` +
      `?secret=${encodeURIComponent(secret)}&issuer=${issuer}&algorithm=SHA1&digits=6&period=30`;
    import("qrcode")
      .then(({ default: QRCode }) => QRCode.toDataURL(uri, { margin: 4, scale: 5 }))
      .then(data => { if (active) setQr(data); })
      .catch(() => { if (active) setQr(""); });
    return () => { active = false; };
  }, [email, secret]);

  return (
    <section className="space-y-3 rounded-md border p-3">
      <strong>Aktivasi Google Authenticator</strong>
      {qr === null && <p role="status">Menyiapkan kode QR…</p>}
      {qr === "" && <p role="alert">Kode QR tidak dapat ditampilkan. Gunakan kunci manual.</p>}
      {qr && <>
        <p>Di Google Authenticator, ketuk + lalu pilih Pindai kode QR.</p>
        <Image unoptimized src={qr} alt="Kode QR aktivasi Google Authenticator"
          width={240} height={240} className="mx-auto h-auto max-w-full" />
      </>}
      <details open={qr === ""}>
        <summary className="cursor-pointer font-medium">Masukkan kunci secara manual</summary>
        <p className="mt-2">Pilih jenis kunci berbasis waktu untuk {email}.</p>
        <code className="block select-all break-all rounded bg-muted p-2">{secret}</code>
      </details>
      <p>Rahasiakan kode QR dan kunci ini. Masukkan 6 digit dari aplikasi untuk menyelesaikan aktivasi.</p>
    </section>
  );
}
