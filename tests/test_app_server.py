"""The key, the limits, the kill switch and bypass attempts against the running server."""

import http.client
import json
import threading

import pytest

from audit_app import admin
from audit_app.quota import LimitReached, Quota, load_config
from audit_app.server import AppServer
from web.build import build

KEY = "local-key-for-tests-only-123456"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return build(tmp_path_factory.mktemp("site"))


@pytest.fixture
def server(site, tmp_path):
    audited = []
    quota = Quota({"daily_limit": 3, "monthly_limit": 100}, tmp_path)

    def fake_audit(url):
        audited.append(url)
        return {"report": {}}

    app = AppServer(0, site, KEY, quota, audit=fake_audit)
    threading.Thread(target=app.serve_forever, daemon=True).start()
    app.audited = audited
    yield app
    app.shutdown()
    app.server_close()


def send(server, method="POST", path="/api/audit", host=None, headers=None, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    host = host or f"127.0.0.1:{server.server_port}"
    connection.request(method, path, body, {"Host": host, **(headers or {})})
    response = connection.getresponse()
    return response.status, response.read()


def post(server, key=KEY, origin=None, body=None, host=None):
    host = host or f"127.0.0.1:{server.server_port}"
    body = body or json.dumps({"url": "https://example.com", "authorized": True})
    headers = {"Origin": origin or f"http://{host}", "Content-Type": "application/json",
               "Authorization": f"Bearer {key}"}
    return send(server, host=host, headers=headers, body=body)[0]


def test_an_audit_needs_the_key_and_the_applications_own_page(server):
    assert post(server) == 200
    assert post(server, key="wrong") == 401
    assert post(server, key="") == 401
    assert post(server, origin="https://evil.example") == 403
    assert len(server.audited) == 1


@pytest.mark.parametrize("body", [
    json.dumps({"url": "https://example.com"}),
    json.dumps({"url": "https://example.com", "authorized": "yes"}),
    json.dumps(["https://example.com"]), "not json", "x" * 5000,
])
def test_a_request_without_confirmed_permission_is_refused(server, body):
    assert post(server, body=body) == 400
    assert server.audited == []


def test_other_host_names_get_nothing(server):
    for host in ("web-auditor.pages.dev", "evil.example", "192.168.1.20:8787"):
        assert send(server, "GET", "/", host=host)[0] == 403
        assert post(server, host=host) == 403
    assert server.server_address[0] == "127.0.0.1"
    assert server.audited == []


def test_the_daily_limit_is_enforced_by_the_server(server):
    assert [post(server) for _ in range(5)] == [200, 200, 200, 429, 429]
    assert len(server.audited) == 3


def test_the_kill_switch_works_while_running(server):
    admin.main(["stop"], server.quota)
    assert post(server) == 429
    admin.main(["start"], server.quota)
    assert post(server) == 200


def test_repeated_wrong_keys_lock_the_application(server):
    for _ in range(20):
        post(server, key="guess")
    assert post(server) == 429


def test_only_the_local_page_is_marked_as_live(server, site):
    assert b'name="audit-api"' in send(server, "GET", "/")[1]
    assert 'name="audit-api"' not in (site / "index.html").read_text(encoding="utf-8")


def test_a_damaged_usage_record_stops_audits(tmp_path):
    quota = Quota(load_config(tmp_path), tmp_path)
    (tmp_path / "usage.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(LimitReached, match="paused"):
        quota.take()


def test_limits_come_from_the_settings_file(tmp_path):
    assert load_config(tmp_path) == {"daily_limit": 5, "monthly_limit": 100}
    (tmp_path / "config.json").write_text('{"daily_limit": 1}', encoding="utf-8")
    assert load_config(tmp_path)["daily_limit"] == 1
    (tmp_path / "config.json").write_text('{"daily_limt": 1}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(tmp_path)
