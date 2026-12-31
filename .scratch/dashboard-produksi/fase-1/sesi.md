# Tiket 06 · Autentikasi dan sesi dashboard

31 Desember 2026 · Salinan kerja 0bab090 dengan perubahan lokal. [Tiket](../issues/06-auth.md) · [Migrasi](../../../migrations/versions/0093_web_session_limits.py) · [Validasi setiap permintaan](../../../app/core/device_sessions.py) · [API](../../../app/api/v1/endpoints/web_security.py) · [Uji autentikasi](../../../tests/test_web_security.py) · [Uji UI](../../../frontend/src/components/settings/browser-sessions.test.tsx)

## Aturan yang diuji

- Pertahankan MFA web dan passkey wajib Super Admin. Pemberian peran biasa harus cocok dengan organisasi akun. Identitas dan izin diperiksa ulang di server. Peran tanpa cakupan organisasi yang sah tidak memberi akses web.
- Setiap keluarga sesi web berakhir paling lambat 12 jam sejak diterbitkan. Pada 30 menit tanpa aktivitas, akses dan refresh gagal. Polling, daftar sesi dan rotasi token tidak menghitung aktivitas. Peramban aktif melaporkan interaksi tepercaya paling sering setiap 30 detik. Ambang dapat terasa lebih pendek hingga 30 detik. Server tidak dapat membuktikan keberadaan manusia dari sinyal peramban.
- Verifikasi lima menit berlaku pada kepercayaan peramban dan pemeriksaan perangkat. Ekspor klien tetap memerlukan izin sekali pakai. Mengganti token tidak memperbarui verifikasi.
- Di Peramban dan sesi, pengguna internal dengan dashboard.read dapat membuka mode monitor. Layar hanya menampilkan tiga angka dan waktu pembaruan. Sesi monitor melewati batas idle hingga batas absolut 12 jam. Tidak ada perpanjangan otomatis atau penentuan akhir shift dari roster. API hanya mengizinkan informasi sesi dan izin, ringkasan monitor, keluar dan verifikasi ulang. Tantangan passkey untuk keluar terikat pada sesi dan saat masuk mode monitor.
- Keluar dari semua perangkat mencabut refresh untuk akun tersebut dan menaikkan versi token. Pendaftaran perangkat dan faktor kedua tetap ada. Uji mencakup dua browser dan perangkat seluler kompatibilitas lama. Perangkat fisik belum diuji.

## Migrasi dan pemulihan

Hentikan instance lama sebelum migrasi 0093 dan aktifkan API serta web yang sesuai bersama-sama. Semua sesi web lama perlu login ulang karena aktivitas terakhir tidak diketahui. Downgrade tidak mengaktifkan kembali token yang dicabut. Jika harus kembali ke versi lama, hentikan lalu lintas, cabut sesi web termasuk monitor sebelum menghapus kolom, lalu uji kembali autentikasi. Hindari menjalankan API lama pada sesi monitor.

## Regresi

Tiga kasus lama mengubah peran global tanpa menetapkan organisasi pengguna biasa. Fixture sekarang memberikan organisasi yang sah dan kasus negatif terpisah membuktikan penolakan organisasi kosong atau salah. Pemeriksaan respons tiket MFA mengharuskan private dan no-store sesuai middleware. Tidak ada pelonggaran pemeriksaan server.

Jalankan dari root dengan data sintetis pada database sekali pakai.

```sh
scripts/test-isolated.sh tests/test_web_security.py tests/test_rls.py tests/test_device_sessions.py tests/test_dashboard_isolation.py
cd frontend
npm run typecheck
npm test
```

Peninjau otomatis Codex. Peninjauan manusia, UAT lintas tab pada peramban nyata, passkey perangkat fisik dan persetujuan produksi masih terbuka.

## Hasil akhir lokal

Pada 31 Desember 2026, 33 uji backend lulus dalam 118,73 detik dengan delapan peringatan. Cakupan meliputi 18 uji keamanan web, tiga RLS, sembilan perangkat dan tiga isolasi dashboard. Seluruh 206 uji Vitest, pemeriksaan tipe dan ESLint pada berkas frontend yang diubah lulus. [Hasil RLS dan migrasi](rls.md).
