# Pisahkan pencabutan akses perangkat dari peninjauan bukti kehadiran

Pencabutan akses satu perangkat harus segera menghentikan sesinya tanpa mengganggu sesi web yang tidak terkait. Bukti yang belum tersinkronisasi mungkin berasal dari shift yang sah, sehingga peninjauan bukti harus tetap dimungkinkan tanpa mengaktifkan kembali perangkat.

## Sesi dan bukti

- Server memeriksa status perangkat pada setiap permintaan seluler terautentikasi. Penangguhan atau pencabutan segera membatalkan akses dan sesi penyegaran terkait. Jika ada dugaan pengambilalihan akun, tinjau seluruh sesi dan cabut semuanya bila pengambilalihan terkonfirmasi.
- Perangkat terdaftar dan terverifikasi memerlukan izin luring sekali pakai dari server sebelum koneksi terputus, terpisah dari sesi kehadiran reguler. Perangkat menandatangani bukti dan menyimpannya secara terenkripsi. Pengiriman dibatasi hingga 24 jam sejak kejadian. Server memvalidasi setiap pengajuan dan mewajibkan peninjauan setelah sinkronisasi.
- Setelah pencabutan, bukti tertunda yang dapat diverifikasi secara independen hanya boleh diproses melalui pemulihan terkendali dan pemeriksaan manual oleh pihak berwenang. Jangan membuka kembali akses normal untuk sinkronisasi.
- Untuk kehadiran darurat, supervisor berwenang memverifikasi identitas personel dan melampirkan alasan serta bukti pendukung. Catat proses dalam log audit dan wajibkan persetujuan independen. Pengaju tidak dapat menyetujui pengajuannya sendiri.

## Pembatasan bertahap

Beri tahu personel setiap kali ada upaya pendaftaran baru. Terapkan jeda sementara untuk kegagalan verifikasi wajah berulang, tolak dan catat tanda tangan tidak sah, serta blokir operasi sensitif jika modifikasi aplikasi terbukti. Satu sinyal mencurigakan tidak cukup untuk mengunci akun secara permanen.

Batasi pemindahan mandiri hingga satu kali dalam 30 hari. Permintaan berulang memerlukan tinjauan HR dan pemindahan tambahan memerlukan persetujuan HR. Penangguhan perangkat hilang selalu tersedia. Penggantian darurat dapat melewati masa tunggu dengan otorisasi dan alasan yang tercatat dalam log audit.
