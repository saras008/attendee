# Tencent CLB dengan TLS manual pada kedua server

Gunakan bersama [prosedur cluster](CLUSTER_DEPLOYMENT.md). Domain utama tetap di cPanel. Arahkan DNS attendance dan api ke alamat publik CLB. Pastikan record AAAA juga benar jika ada. Gunakan listener **TCP** 80 dan 443 ke port yang sama pada kedua node, tanpa PROXY protocol. Jika listener HTTPS atau TCP SSL melakukan terminasi TLS, sertifikat publik tetap harus diperbarui di CLB. Periksa listener sebelum beralih.

Saat migrasi dari Caddy, ganti overlay `docker-compose.cluster-caddy.yml` dengan `docker-compose.cluster-nginx.yml`. Ubah nama `CADDY_BIND_IP` dan `CADDY_TLS_DIR` menjadi `NGINX_BIND_IP` dan `NGINX_TLS_DIR`. Hentikan proxy lama setelah node keluar dari rotasi agar port tersedia.

## Konfigurasi setiap node

Pertahankan proyek dan nilai rahasia lama. Pada .env masing-masing node tambahkan `:docker-compose.cluster-nginx.yml` di akhir COMPOSE_FILE setelah berkas peran. Contoh primary

```dotenv
COMPOSE_FILE=docker-compose.cluster.yml:docker-compose.cluster-primary.yml:docker-compose.cluster-nginx.yml
APP_URL=https://attendance.griyaresikmandiri.com
API_URL=https://api.griyaresikmandiri.com
NGINX_TLS_DIR=/etc/attendance/tls
NGINX_BIND_IP=10.0.0.10
```

Pada secondary gunakan docker-compose.cluster-secondary.yml sebagai berkas kedua. Ganti IP contoh dengan IP privat lokal (PRIMARY_BIND_IP di primary dan REPLICA_BIND_IP di secondary). Saat promosi pertahankan overlay Nginx terakhir dan IP lokal, perbarui peran dan alamat primary di kedua node sesuai prosedur failover.

- Batasi akses 80/443 melalui CLB sesuai mode penerusan sumber Tencent. Izinkan juga secondary ke primary TCP 443 privat untuk tiga jalur operasi khusus primary. Nginx secondary memverifikasi TLS menggunakan nama dashboard. Jangan buka 3000 atau 8000.
- Batasi TCP 8080 ke pemeriksa kesehatan CLB. Gunakan HTTP GET /api/health/lb ke port 8080, hanya respons 200 dianggap sehat. Jangan buat listener publik 8080.
- Dashboard tetap memakai BFF. Untuk build Flutter production gunakan `--dart-define=APP_ENV=production --dart-define=API_BASE_URL=https://api.griyaresikmandiri.com/api/v1`. API publik meneruskan /api/v1/* kecuali operasi backup, system-health dan governance. Otorisasi tetap di FastAPI.

## Sertifikat dan aktivasi

Buat direktori privat di luar checkout pada kedua node. Salin empat berkas PEM dari cPanel. Setiap .crt berisi sertifikat domain diikuti CA bundle intermediate. Setiap .key adalah pasangan kunci privat tanpa passphrase. Jika satu sertifikat SAN atau wildcard mencakup kedua nama, gunakan salinan pasangan yang sama untuk kedua nama berkas.

```sh
sudo install -d -m 700 /etc/attendance/tls
# Setelah menyalin attendance.crt, attendance.key, api.crt dan api.key
sudo chmod 600 /etc/attendance/tls/{attendance,api}.{crt,key}
sudo openssl x509 -in /etc/attendance/tls/attendance.crt -noout -dates -checkhost attendance.griyaresikmandiri.com
sudo openssl x509 -in /etc/attendance/tls/api.crt -noout -dates -checkhost api.griyaresikmandiri.com
docker compose config -q
docker compose run --rm --no-deps nginx nginx -t
```

Periksa masa berlaku dan kecocokan kedua nama. Untuk instalasi baru lanjutkan prosedur cluster. Pada instalasi berjalan, uji di staging dahulu. Perubahan jaringan membuat ulang web dan API. Keluarkan satu node dari rotasi, tunggu koneksi selesai dan pastikan node lain sehat. Jangan hentikan database atau replika. Sesudah preflight dan build rilis yang sesuai, jalankan `docker compose up -d --no-deps api web nginx`. Pastikan tidak ada Nginx lain yang memakai port sama. Jika beralih dari HAProxy port 3000, siapkan target CLB terpisah sebelum memindahkan trafik. Uji sebelum memasukkan node kembali. Ulangi pada node lainnya.

```sh
# Dari jaringan privat yang diizinkan, gunakan IP node yang diuji
IP=10.0.0.10
curl -fsS "http://$IP:8080/api/health/lb"
for host in attendance.griyaresikmandiri.com api.griyaresikmandiri.com; do
  curl --resolve "$host:443:$IP" -sS -o /dev/null -w '%{http_code}\n' "https://$host/"
done
```

Dashboard seharusnya merespons atau mengalihkan ke login. Root API mengembalikan 404. Uji login dashboard dan aplikasi mobile serta akses operasi primary melalui secondary. Periksa juga kedua nama melalui CLB.

## Rotasi manual tanpa restart

Satu node per giliran. Simpan cadangan privat pasangan lama di luar direktori mount. Salin berkas baru ke direktori yang sama tanpa mengganti direktori itu sendiri. Periksa nama dan tanggal seperti di atas. Jalankan dari direktori proyek

```sh
docker compose exec -T nginx nginx -t &&
docker compose exec -T nginx nginx -s reload
```

Verifikasi SHA-256 sertifikat yang disajikan untuk masing-masing nama dengan openssl s_client menggunakan -servername dan bandingkan dengan openssl x509 -fingerprint -sha256 -noout pada .crt baru. Jika gagal, pulihkan pasangan lama dan ulangi validasi serta reload. Nginx tidak memperbarui sertifikat ini otomatis.

## Login pertama super_admin dengan passkey

Gunakan asal dashboard yang sama pada kedua node, termasuk saat berpindah melalui CLB. Pastikan DNS publik mengarah ke listener yang benar, sertifikat dipercaya untuk nama dashboard, waktu kedua server sinkron, migrasi dan bootstrap selesai. Database yang sudah memiliki pengguna tidak otomatis mendapat admin baru. Gunakan akun yang memang ada. Jangan membuka pendaftaran umum.

1. Gunakan `APP_URL=https://attendance.griyaresikmandiri.com` tanpa slash akhir. Build ulang web saat mengubah domain. Pada kedua node Compose meneruskan nilai ini ke aplikasi web, WEB_MFA_ORIGIN dan CORS_ORIGINS. Pastikan WEB_MFA_ENABLED dan COOKIE_SECURE aktif, serta DEVICE_WEB_BFF_KEY konsisten di web dan API tanpa mencetak nilainya. Jangan gunakan domain API sebagai alamat login.
2. Periksa DNS serta TLS dari luar jaringan server. Pastikan halaman login terbuka tanpa peringatan dan tidak dialihkan ke domain lain.

   ```sh
   curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
     --output /dev/null --write-out '%{http_code} %{url_effective}\n' \
     https://attendance.griyaresikmandiri.com/login
   ```

3. Setelah memverifikasi identitas dan kepemilikan alamat surel independen, operator berwenang menjalankan perintah berikut sekali di terminal privat primary dengan konteks Compose produksi yang benar. Perintah ini menulis data aktivasi akun. Jangan jalankan di log CI atau kirim hasilnya ke percakapan.

   ```sh
   docker compose exec api python -m scripts.provision_security --interactive --primary-origin
   ```

4. Berikan kode sekali pakai langsung kepada pemilik melalui jalur terverifikasi. Masuk menggunakan email dan password admin, masukkan kode dalam 15 menit dan daftarkan passkey dengan verifikasi pengguna. Simpan kode pemulihan secara privat lalu pilih **Kode sudah disimpan, lanjut masuk**. Super admin wajib memakai passkey. Kode aktivasi berbeda dari OTP aplikasi autentikator.
5. Periksa akses dashboard, ubah kata sandi awal, keluar lalu masuk kembali dengan passkey. Periksa kedua node melalui CLB. Jika kredensial sudah terdaftar pada domain lama, ikuti [prosedur pengelolaan faktor](device-binding.md) sebelum migrasi. Jangan menghapus profil atau menonaktifkan MFA.

### Uji lokal tanpa DNS publik

Dari akar repositori, dengan Docker, dependensi Python dan frontend serta Chromium Playwright lokal tersedia, jalankan

```sh
bash scripts/test-isolated.sh --passkey-browser https://attendance.griyaresikmandiri.com
```

Chromium menggunakan halaman simulasi yang dicegat lokal dan autentikator virtual. Tes menggunakan akun super_admin sintetis, layanan aktivasi yang sama dan PostGIS sementara. Pengujian ini tidak mencakup CLB, sertifikat, DNS, bootstrap database produksi atau perangkat pengguna.
