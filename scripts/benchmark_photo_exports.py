"""Standalone synthetic renderer benchmark. No database, network or user data."""

import resource
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image

from app.phase6.photos import render


def benchmark(root, people=500):
    fixture = root / "synthetic.jpg"
    Image.effect_noise((300, 300), 60).convert("RGB").save(fixture, quality=70)
    start = perf_counter()
    meta = {
        "org": "Example",
        "address": "Test",
        "client": "Synthetic",
        "site": "Site",
        "line": "security",
        "refs": {"c": "C"},
        "zone": "Asia/Jakarta",
        "created": "2026-02-01",
        "revision": 1,
        "start": "2026-01-01",
        "end": "2026-01-31",
        "final": True,
    }
    files = []
    for offset in range(0, people, 25):
        rows = []
        images = {}
        for i in range(offset, min(offset + 25, people)):
            for day in range(26):
                d = str(date(2026, 1, 1) + timedelta(days=day))
                keys = [f"{i}-{day}-{kind}" for kind in ("in", "out")]
                for k in keys:
                    p = root / (k + ".jpg")
                    p.hardlink_to(fixture)
                    images[k] = p
                rows.append(
                    {
                        "person": str(i),
                        "day": d,
                        "name": f"Example {i}",
                        "status": "present",
                        "contract": "c",
                        "times": [d + "T01:00:00Z", d + "T09:00:00Z"],
                        "photos": keys,
                    }
                )
        path = root / f"{offset}.pdf"
        render.pdf(path, meta, rows, images, str(offset), "https://example.test/verify", None)
        files.append(path)
        for p in images.values():
            p.unlink()
    sizes = []
    for batch in render.packages(files):
        out = root / "sample.zip"
        render.archive(batch, out)
        sizes.append(out.stat().st_size)
    print(
        {
            "maxrss": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "seconds": round(perf_counter() - start, 2),
            "people": people,
            "photos": 52 * people,
            "jpeg": fixture.stat().st_size,
            "pdfs": len(files),
            "zip_bytes": sizes,
        }
    )


if __name__ == "__main__":
    from reportlab import rl_config

    rl_config.useA85 = False
    with TemporaryDirectory() as d:
        benchmark(Path(d))
