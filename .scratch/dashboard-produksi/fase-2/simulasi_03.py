"""Simulasi offline usulan v1. Tidak terhubung dengan aplikasi atau database."""

import csv
from pathlib import Path

with Path(__file__).with_name("matriks-03-v1.csv").open(encoding="utf-8") as source:
    rows = list(csv.DictReader(source))

sites = {"A1": "A", "A2": "A", "B1": "B"}
grants = [("Finance", "A", None), ("Koordinator Wilayah", "A", "A1")]


def sources(current, org, site, module, action, *, mfa=True):
    if not mfa or (site is not None and sites.get(site) != org):
        return set()
    found = set()
    for profile, tenant, assigned in current:
        if tenant != org or tenant not in sites.values():
            continue
        for row in rows:
            if row["profil"] != profile or row["modul"] != module:
                continue
            if action != "agregat" or row[action] != "ya":
                continue
            scope = row["lingkup"]
            if scope == "organisasi" and site is None and assigned is None:
                found.add(profile)
            if scope == "lokasi_organisasi" and site and assigned is None:
                found.add(profile)
            if scope == "lokasi_ditunjuk" and site and assigned == site:
                found.add(profile)
    return found


def verify():
    profiles = {"Direktur", "Finance", "Manajer Operasional", "Koordinator Wilayah"}
    modules = {"kehadiran", "cakupan"}
    assert len(rows) == 8
    assert {(r["profil"], r["modul"]) for r in rows} == {(p, m) for p in profiles for m in modules}
    blocked = {
        "detail",
        "tambah",
        "ubah",
        "nonaktifkan",
        "setujui",
        "terbitkan",
        "ekspor",
        "sensitif",
        "kelola_akses",
    }
    for row in rows:
        assert row["versi"] == "v1" and row["status"] == "usulan"
        assert set(row) == blocked | {"versi", "status", "profil", "modul", "lingkup", "agregat"}
        assert all(row[k] == "tidak" for k in blocked)
        p, m = row["profil"], row["modul"]
        site = None if p in {"Direktur", "Finance"} else "A1"
        grant = (p, "A", site if p == "Koordinator Wilayah" else None)
        expected = set() if (p, m) == ("Finance", "cakupan") else {p}
        assert sources([grant], "A", site, m, "agregat") == expected
        assert not sources([grant], "A", site, m, "agregat", mfa=False)
        assert not sources([grant], "B", "B1" if site else None, m, "agregat")
        assert not sources([grant], "A", None if site else "A1", m, "agregat")
        assert not sources([grant], "A", site, "payroll", "agregat")
    assert not sources(grants, "A", "A2", "cakupan", "agregat")
    assert not sources(grants, "A", "B1", "kehadiran", "agregat")
    assert not sources([("Koordinator Wilayah", "A", None)], "A", None, "kehadiran", "agregat")
    for label, current in [("Sebelum", grants[:1]), ("Sesudah", grants), ("Dicabut", grants[:1])]:
        total = sources(current, "A", None, "kehadiran", "agregat")
        local = sources(current, "A", "A1", "cakupan", "agregat")
        assert total == {"Finance"}
        assert local == ({"Koordinator Wilayah"} if label == "Sesudah" else set())
        assert not sources(current, "A", "A1", "kehadiran", "ekspor")
        print(label, "total A =", sorted(total), "cakupan A1 =", sorted(local), "ekspor = ditolak")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Jalankan tanpa optimisasi agar pemeriksaan aktif.")
    verify()
