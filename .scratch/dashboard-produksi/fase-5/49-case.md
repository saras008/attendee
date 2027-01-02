# 49 · Tindak lanjut masalah operasional

Basis 86b6f0a dengan perubahan lokal. Tinjauan integrasi oleh koordinator Fase 5. Pengesahan produksi dan UAT pemilik proses masih terbuka.

Sebelumnya [publikasi kekurangan](../../../tests/test_matrix_shortage.py) menyimpan kekurangan dan status tindak lanjut pada persetujuan jadwal. [Layanan masalah](../../../app/phase6/operations_cases.py) kini membuat kasus dalam transaksi saat pengecualian disetujui. Di [Ringkasan](../../../frontend/src/components/dashboard/operations-cases.tsx), pilih satu lokasi dan gunakan **Catat kekurangan shift berjalan** untuk menghitung ulang data roster di server. Jumlah personel dihitung per lokasi, layanan, tanggal tugas dan shift. Beberapa tujuan pada shift yang sama digabung. Indeks unik PostgreSQL dan kunci baris memastikan pemindaian ulang tidak menggandakan kasus atau mengulang waktu respons.

**Penanganan** dimulai saat petugas menerima masalah. Petugas mencatat langkah dan referensi dokumen internal bila diperlukan. Perubahan menyimpan waktu, riwayat, revisi dan audit. Pengelola berbeda memverifikasi atau mengembalikan pekerjaan. Pengelola dapat mengambil alih kasus saat petugas tidak tersedia dan membuka kembali masalah selesai. Pergantian jadwal tidak menghapus jejak. Penutupan masalah memerlukan verifikasi terpisah. Bukti berupa nomor referensi, tanpa unggah foto atau data pribadi.

**Kebijakan lokasi** dapat diatur HR sesuai lingkup atau Super Admin. Batas awal 5 menit untuk masalah kritis dan 15 menit untuk prioritas tinggi. Salinan kebijakan pada kasus lama tetap berlaku. Jalur bawaan memakai supervisor, Korlap, admin lokasi dan HR karena kewenangan baru tiket 03 belum disahkan. Penerima harus aktif dan berwenang. Kelompok tanpa penerima dilompati. [Worker notifikasi](../../../app/jobs/operations_delivery.py) menangani satu tingkat saat tenggat terlewati, memakai kunci baris dan antrean dalam transaksi yang sama. Keterlambatan aktual mengikuti waktu polling dan kesehatan worker. SOS tetap memakai jalur darurat terpisah. Akses kasus dibatasi bagi pengelola internal, tanpa akses akun klien dan auditor.

## Verifikasi lokal

Tiga tes backend lulus, termasuk dua peringatan dari lingkungan pengujian. Tiga tes antarmuka lulus, termasuk pengaturan jalur eskalasi. Ruff pada berkas layanan, migrasi dan tes, serta ESLint pada panel dan tes web lulus.

- [Tes API dan migrasi](../../../tests/test_operations_cases.py) serta [regresi jadwal](../../../tests/test_matrix_shortage.py) menggunakan PostgreSQL/PostGIS sementara dengan data sintetis melalui `bash scripts/test-isolated.sh tests/test_operations_cases.py tests/test_matrix_shortage.py`. Pengujian mencakup penolakan lintas lokasi, dua pemindaian, dua worker pada tenggat, satu eskalasi, revisi usang, verifikasi independen, pembukaan kembali dan DDL.
- [Tes web](../../../frontend/src/components/dashboard/operations-cases.test.tsx) menggunakan `npm test -- src/components/dashboard/operations-cases.test.tsx` dari frontend. Pergantian filter saat permintaan lama berjalan dan kegagalan sumber diuji terpisah.

## Pemulihan dan batas aktivasi

[Migrasi 0117](../../../migrations/versions/0117_operations_cases.py) membawa kekurangan yang sudah disetujui dan masih aktif. Periksa kasus lama yang sudah jatuh tempo sebelum mengaktifkan worker. Gunakan satu rilis yang juga memuat migrasi notifikasi dan hak basis data Fase 5. Saat regresi, batasi tampilan dan pertahankan jalur peringatan lama. Penurunan skema ditolak bila kebijakan atau kasus sudah tersimpan. Jangan hapus volume atau riwayat. Uji rute petugas piket, pengiriman perangkat dan persetujuan batas kontraktual di staging sebelum rilis.
