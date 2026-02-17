"""Minimal tests for perfeto package (used by backend)."""
import pytest
import perfeto


def test_perfeto_constants():
    assert perfeto.DEFAULT_TIMEOUT_S == 30
    assert perfeto.MAX_VUS_CAP == 20
    assert perfeto.PERFETO_DIR == ".perfeto"


def test_perfeto_ssrf_allowed():
    ok, err = perfeto.ssrf.is_url_allowed("https://api.example.com/", allow_private_in_dev=True)
    assert ok is True
    assert err == ""


def test_perfeto_ssrf_blocks_metadata():
    ok, err = perfeto.ssrf.is_url_allowed("http://169.254.169.254/", allow_private_in_dev=False)
    assert ok is False
    assert "SSRF" in err or "Blocked" in err or "169" in err
