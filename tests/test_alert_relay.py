import json

import httpx

from app.jobs.alert_relay import deliver


def event(directory, minute, signal, level):
    path = directory / f"{minute}-{signal}.json"
    path.write_text(
        json.dumps({"minute": minute, "signal": signal, "level": level, "stage": "pilot"})
    )
    return path


def test_ack_required_and_order_preserved_per_signal(tmp_path):
    requests = []

    def receiver(request):
        assert request.headers["authorization"] == "Bearer synthetic"
        message = request.headers["idempotency-key"]
        requests.append(message)
        if len(requests) == 1:
            raise httpx.ConnectError("Synthetic outage")
        if len(requests) == 3:
            return httpx.Response(200, json={"ack": "another-message"})
        return httpx.Response(200, json={"ack": message})

    event(tmp_path, 100, "database", "critical")
    event(tmp_path, 100, "sos", "critical")
    event(tmp_path, 101, "database", "recovered")
    with httpx.Client(transport=httpx.MockTransport(receiver)) as client:
        args = (client, tmp_path, "https://synthetic.invalid", "synthetic")
        assert not deliver(*args)
        assert requests == ["pilot-100-database-critical", "pilot-100-sos-critical"]
        assert not deliver(*args)
        assert requests[-1] == requests[0]
        assert deliver(*args)
        assert requests[-2:] == [requests[0], "pilot-101-database-recovered"]
        assert not list(tmp_path.iterdir())


def test_invalid_payload_and_redirect_are_never_forwarded(tmp_path):
    sent = []

    def receiver(request):
        sent.append(request.headers["idempotency-key"])
        return httpx.Response(302, headers={"Location": "https://unexpected.invalid"})

    event(tmp_path, 100, "sos", "critical")
    event(tmp_path, 101, "database", "unexpected")
    event(tmp_path, 102, "api", "critical").write_text('{"data":"private"}')
    (tmp_path / "103-api.json").symlink_to(tmp_path / "100-sos.json")
    with httpx.Client(transport=httpx.MockTransport(receiver)) as client:
        assert not deliver(client, tmp_path, "https://synthetic.invalid", "synthetic")
    assert sent == ["pilot-100-sos-critical"]
    assert len(list(tmp_path.iterdir())) == 4
