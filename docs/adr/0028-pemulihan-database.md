# Verifikasi pemulihan database sebelum beralih dan pertahankan jejak audit

Pemulihan lintas organisasi dapat menghilangkan perubahan setelah waktu cadangan, termasuk catatan tindakan pemulihan itu sendiri. Selama pemeliharaan, hentikan penulisan, wajibkan cadangan Pre-Restore, lalu verifikasi hasil pemulihan di database terpisah sebelum beralih agar kegagalan tidak merusak database aktif. Simpan audit pencadangan dan pemulihan di luar database yang dipulihkan agar riwayat tindakan tetap tersedia.
