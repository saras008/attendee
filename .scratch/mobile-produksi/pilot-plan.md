# Rencana pilot 14 hari

**Belum dijadwalkan.** Mulai hari pertama hanya setelah [checklist pra-pilot](production-checklist.md) dan keputusan 34 lengkap. Pilih 1–2 lokasi yang mencakup shift malam, koneksi buruk dan pekerjaan peserta. Tentukan pengganti penanggung jawab tiap shift. Pisahkan periode ini dari masa transisi pendaftaran 14 hari dalam ADR 0012.

| Hari | Total peserta aktif | Fokus | Syarat maju |
|---|---|---|---|
| 1–3 | 5–10 | Login, perangkat, masuk/pulang dan bukti | Cocokkan penugasan dan penerimaan, selesaikan penghalang login |
| 4–7 | 15–25 | Pekerjaan per layanan, luring, malam, pemulihan | Pastikan antrean pulih dan supervisor memahami jalur darurat |
| 8–14 | 20–50 | Operasi penuh, pergantian shift dan stabilitas | Nilai seluruh Q18 dan terbitkan keputusan tertulis |

## Sebelum dan sesudah setiap shift

1. Supervisor memeriksa penugasan, izin luring, kesiapan perangkat, nomor darurat dan petugas bantuan.
2. Piket memeriksa kesehatan layanan, laporan terakhir serta notifikasi kritis. Gunakan simulasi di staging untuk gangguan yang disengaja.
3. Setelah shift, HR mencocokkan penugasan dengan ID transaksi dan bukti. Pisahkan Menunggu Sinkronisasi, Perlu tinjauan, penolakan bisnis dan kegagalan teknis. Catat konflik sebelum penggajian.
4. QA menutup laporan harian dengan versi, kelas perangkat, lokasi tersamarkan, tugas, pembilang/penyebut, P95, jumlah kasus, insiden dan keputusan lanjut atau tunda.

## Jika aplikasi gagal

Petugas menjaga bukti yang tersedia. Supervisor memeriksa identitas, mencatat waktu, alasan dan bukti sesuai kewenangan. Ajukan Kehadiran darurat untuk persetujuan independen. Bila server tidak tersedia, catat melalui prosedur cadangan yang disahkan dan ajukan ketika pulih. HR mencocokkan pengajuan dan catatan yang muncul kemudian. Jangan menghitung dua kali atau menetapkan Alpa sebelum pemeriksaan selesai.

Jika gangguan melewati izin luring, ikuti validasi manual ADR 0025. Perangkat dicabut memakai pemulihan terkendali ADR 0010. Pengecualian layanan eksternal mengikuti ADR 0012 dan kebijakan darurat lokasi mengikuti ADR 0017.

## Keputusan harian

Hentikan penambahan peserta saat insiden berat, bukti hilang atau pengukuran tidak dapat dipercaya. Ikuti [eskalasi](risk-register.md). Uji ulang versi perbaikan dan laporkan periode pengamatan tiap build secara terpisah. Jika hasil belum memadai, tunda perluasan. Setelah hari ke-14, serahkan hasil Q18 kepada tujuh penanggung jawab Q78. Perluasan mengikuti [tahap massal](production-checklist.md).
