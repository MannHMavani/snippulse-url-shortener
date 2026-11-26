"""URL validation and SSRF protection tests."""

import pytest

from core.config import settings
from core.helpers.url_validator import validate_and_normalize_url
from core.response import APIBadRequest


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "https://user:pass@example.com/secret",
        "https://example.com/\r\nInjected: header",
        "http://localhost/admin",
        "http://sub.localhost/test",
        "http://internal-service.local/api",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://127.0.0.1:8000/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/private",
        "http://172.16.0.1/private",
        "http://192.168.1.1/router",
        "http://100.64.0.1/cgnat",
        "http://[::1]/loopback",
        "http://[::ffff:127.0.0.1]/mapped",
        "http://2130706433/numeric-loopback",
        "http://0x7f000001/hex-loopback",
        "https://" + "a" * 2050 + ".com",
    ],
)
async def test_blocks_unsafe_and_ssrf_urls(bad_url: str) -> None:
    with pytest.raises(APIBadRequest):
        await validate_and_normalize_url(bad_url)


@pytest.mark.asyncio
async def test_blocks_dns_resolving_to_private_ip() -> None:
    async def _private_dns(_host: str) -> list[str]:
        return ["93.184.216.34", "192.168.10.2"]

    with pytest.raises(APIBadRequest):
        await validate_and_normalize_url("https://rebind.example.com/path", resolver=_private_dns)


@pytest.mark.asyncio
async def test_blocks_self_domain_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SHORT_BASE_URL", "https://sho.rt")
    with pytest.raises(APIBadRequest):
        await validate_and_normalize_url("https://sho.rt/abc1234")


@pytest.mark.asyncio
async def test_allows_valid_public_url() -> None:
    async def _public_dns(_host: str) -> list[str]:
        return ["93.184.216.34"]

    normalized = await validate_and_normalize_url(
        "  HTTPS://Example.COM/docs?a=1&b=2#sec  ",
        resolver=_public_dns,
    )
    assert normalized == "https://Example.COM/docs?a=1&b=2#sec"
