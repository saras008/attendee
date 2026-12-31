# Pilihan lokasi pengumuman berhenti di 100

Status: needs-triage

Prioritas — Sedang

## Skenario dan dampak

Gunakan akun dengan 101 lokasi. Badge menampilkan total 101 tetapi pilihan lokasi hanya berasal dari halaman pertama. Lokasi ke-101 tidak dapat ditargetkan melalui formulir.

## Bukti kode

- `frontend/src/app/(portal)/announcements/page.tsx:82,113,123,178`
- `app/api/v1/endpoints/offices.py:40–46`
- `app/api/v1/pagination.py:6–8`

## Usulan dan kriteria penerimaan

Gunakan pencarian server atau muat seluruh halaman. Uji pemilihan lokasi terakhir dan office_id yang dikirim.

## Comments

Perbaikan lokal sudah diterapkan. Formulir mengambil seluruh halaman lokasi dengan urutan stabil.
