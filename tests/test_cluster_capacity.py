from types import SimpleNamespace

from scripts import check_cluster_capacity as capacity


def test_nominal_capacity_and_low_space():
    gib = capacity.GIB
    disk = {"size": 10**12, "tran": "nvme"}
    usage = SimpleNamespace(total=920 * gib, free=200 * gib)
    assert not capacity.report(32, 125 * gib, usage, [disk])["review"]
    usage.free = 100 * gib
    assert capacity.report(32, 125 * gib, usage, [disk])["review"] == [
        "free_space_below_20_percent"
    ]


def test_no_silent_approval_of_unverified_storage():
    usage = SimpleNamespace(total=500 * capacity.GIB, free=200 * capacity.GIB)
    assert len(capacity.report(16, 64 * capacity.GIB, usage, [])["review"]) == 4


def test_resolve_device_mapper_parents(monkeypatch):
    answers = iter(
        (
            "/dev/mapper/data",
            (
                '{"blockdevices":[{"type":"lvm","children":'
                '[{"type":"disk","size":1000000000000,"name":"nvme0n1","tran":"nvme"}]}]}'
            ),
        )
    )
    monkeypatch.setattr(capacity.subprocess, "check_output", lambda *a, **kw: next(answers))
    assert capacity.storage_devices("/var/lib/docker")[0]["tran"] == "nvme"
