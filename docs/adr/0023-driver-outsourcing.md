# 0023 — Driver sebagai tenaga kerja kontrak klien

Disetujui dalam sepuluh ronde pembahasan. [Spesifikasi](../driver-outsourcing.md)
menjadi acuan untuk organisasi yang beralih. Keputusan ini mengganti kewajiban
kendaraan, perjalanan, order dan driver internal pada ADR 0020 dan cabang
cadangan pada rancangan lama. ADR 0021 dan eksklusivitas pada ADR 0022 tetap berlaku.

Klien memiliki kendaraan dan memberi instruksi langsung. Organisasi mengelola
personel, kesiapan, waktu kerja, dan pemenuhan kontrak. Menunggu dalam keadaan
siap bekerja adalah kerja. Jangan meminta tujuan, penumpang, nomor kendaraan,
kilometer, foto odometer atau jejak perjalanan. Tidak ada pool cadangan.
Kebutuhan tambahan timbul dari kontrak atau posisi yang akan kosong.

Pertahankan satu identitas karyawan dan satu layanan utama aktif. Gunakan modul
bersama untuk data induk, jadwal, kehadiran, izin, BKO, payroll, penagihan,
portal, penilaian dan pengaduan. Aktifkan perluasan pertama untuk Driver saja.
Server memutuskan hak akses, kontrak, kelayakan dan durasi. Setiap perubahan
kebijakan memiliki versi, alasan, pelaku dan tanggal efektif. Bekukan konteks
saat masuk. Hitung riwayat dengan layanan serta kontrak asal.

Mode lama tetap menjadi bawaan saat migrasi. Jangan menghapus bukti atau
mengaktifkan migrasi massal. Selesaikan pekerjaan lama sebelum beralih.
Rilis operasional penuh menunggu seluruh P0 pada [rencana verifikasi](../driver-rollout.md).
