from bbrecon.recon.tools import TOOLS, _parse_httpx, _parse_nuclei, _parse_subfinder


def test_subfinder_parses_hosts():
    out = "a.example.com\nb.example.com\n\n"
    f = _parse_subfinder(out, "example.com")
    assert [x.value for x in f] == ["a.example.com", "b.example.com"]
    assert all(x.kind == "subdomain" for x in f)


def test_httpx_json_line():
    out = '{"url":"https://a.example.com","status_code":200,"title":"Home"}'
    f = _parse_httpx(out, "example.com")
    assert f[0].value == "https://a.example.com"
    assert f[0].extra["status"] == 200


def test_httpx_plain_fallback():
    f = _parse_httpx("https://a.example.com [200]", "example.com")
    assert f[0].kind == "http"


def test_nuclei_severity():
    out = '{"template-id":"cve-2024-1","info":{"name":"RCE","severity":"critical"},"matched-at":"https://x"}'
    f = _parse_nuclei(out, "example.com")
    assert f[0].severity == "critical"
    assert f[0].value == "cve-2024-1"


def test_tool_registry_has_chain():
    assert {"subfinder", "httpx", "nuclei"} <= set(TOOLS)
    assert TOOLS["httpx"].build_args("example.com")[:2] == ["-u", "example.com"]
