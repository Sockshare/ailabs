"""AiLabs Live HTTP / API Endpoint & Passive Security Header Tester.

Lets developers test local or staging REST APIs (`GET`, `POST`, `PUT`, `DELETE`, `HEAD`, `OPTIONS`),
inspect pretty-printed response payloads and timing, and automatically grade passive HTTP security
headers (`CSP`, `HSTS`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
`Permissions-Policy`, `CORS`, `Set-Cookie`, and `Server` banner disclosure).
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List


def _grade_security_headers(headers_lower: Dict[str, str], is_https: bool) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    score = 100

    def _add(header: str, status: str, detail: str, penalty: int, remediation: str) -> None:
        nonlocal score
        score = max(0, score - penalty)
        checks.append({
            "header": header,
            "status": status,
            "detail": detail,
            "remediation": remediation,
        })

    csp = headers_lower.get("content-security-policy", "")
    if csp:
        if "'unsafe-eval'" in csp or "'unsafe-inline'" in csp:
            _add("Content-Security-Policy", "WARN", f"Present but permits unsafe directive: {csp[:90]}", 6, "Replace unsafe-inline / unsafe-eval with nonces or hashes.")
        else:
            _add("Content-Security-Policy", "PASS", csp[:100], 0, "Keep strict CSP directives.")
    else:
        _add("Content-Security-Policy", "MISSING", "Header not set", 16, "Add a Content-Security-Policy header restricting script-src and frame-ancestors.")

    hsts = headers_lower.get("strict-transport-security", "")
    if hsts:
        _add("Strict-Transport-Security", "PASS", hsts[:100], 0, "HSTS active.")
    elif is_https:
        _add("Strict-Transport-Security", "MISSING", "HTTPS endpoint missing HSTS", 14, "Set Strict-Transport-Security: max-age=31536000; includeSubDomains.")
    else:
        _add("Strict-Transport-Security", "INFO", "Not applicable over local HTTP (enforce behind HTTPS proxy)", 0, "Enable HSTS at TLS terminator in production.")

    xcto = headers_lower.get("x-content-type-options", "")
    if xcto.lower() == "nosniff":
        _add("X-Content-Type-Options", "PASS", "nosniff", 0, "MIME sniffing disabled.")
    else:
        _add("X-Content-Type-Options", "MISSING", xcto or "Header not set", 10, "Set X-Content-Type-Options: nosniff.")

    xfo = headers_lower.get("x-frame-options", "")
    if xfo or "frame-ancestors" in csp.lower():
        _add("X-Frame-Options / Clickjacking", "PASS", xfo or "Covered by CSP frame-ancestors", 0, "Clickjacking defense present.")
    else:
        _add("X-Frame-Options / Clickjacking", "MISSING", "Neither X-Frame-Options nor CSP frame-ancestors set", 10, "Set X-Frame-Options: DENY or CSP frame-ancestors 'none'.")

    ref_p = headers_lower.get("referrer-policy", "")
    if ref_p:
        _add("Referrer-Policy", "PASS", ref_p[:80], 0, "Referrer policy set.")
    else:
        _add("Referrer-Policy", "MISSING", "Header not set", 6, "Set Referrer-Policy: strict-origin-when-cross-origin.")

    perm_p = headers_lower.get("permissions-policy", "")
    if perm_p:
        _add("Permissions-Policy", "PASS", perm_p[:80], 0, "Permissions policy configured.")
    else:
        _add("Permissions-Policy", "INFO", "Header not set", 4, "Consider restricting camera/microphone/geolocation via Permissions-Policy.")

    acao = headers_lower.get("access-control-allow-origin", "")
    acac = headers_lower.get("access-control-allow-credentials", "")
    if acao == "*" and acac.lower() == "true":
        _add("CORS Policy", "FAIL", "Wildcard '*' combined with Allow-Credentials: true", 20, "Specify explicit trusted origins instead of '*'.")
    elif acao == "*":
        _add("CORS Policy", "WARN", "Access-Control-Allow-Origin: * (open cross-origin read)", 5, "Restrict CORS origins if endpoint returns sensitive data.")
    else:
        _add("CORS Policy", "PASS", acao or "Same-origin default", 0, "CORS properly scoped.")

    cookie = headers_lower.get("set-cookie", "")
    if cookie:
        low_c = cookie.lower()
        missing_flags = [f for f in ("httponly", "samesite") if f not in low_c]
        if is_https and "secure" not in low_c:
            missing_flags.append("secure")
        if missing_flags:
            _add("Set-Cookie Flags", "WARN", f"Missing flags: {', '.join(missing_flags)}", 10, "Set HttpOnly, Secure, and SameSite=Lax/Strict on cookies.")
        else:
            _add("Set-Cookie Flags", "PASS", "HttpOnly & SameSite present", 0, "Cookie attributes look solid.")

    srv = headers_lower.get("server", "")
    if srv and any(ch.isdigit() for ch in srv):
        _add("Server Banner Disclosure", "INFO", f"Exposes version string: {srv}", 3, "Suppress exact server version numbers in production.")

    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 65:
        grade = "C"
    elif score >= 50:
        grade = "D"
    else:
        grade = "F"

    return {"score": score, "grade": grade, "checks": checks}


def test_http_endpoint(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Send a live HTTP request to a URL and return status, timing, formatted body, and passive security header grade."""
    url = str(payload.get("url") or "").strip()
    if not url:
        raise ValueError("Target URL is required.")
    if not url.startswith(("http://", "https://")):
        url = "http://" + url

    method = str(payload.get("method") or "GET").strip().upper()
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"):
        raise ValueError(f"Unsupported HTTP method: {method}")

    req_headers: Dict[str, str] = {"User-Agent": "AiLabs-APITester/1.0"}
    raw_hdrs = payload.get("headers") or {}
    if isinstance(raw_hdrs, dict):
        for k, v in raw_hdrs.items():
            if str(k).strip():
                req_headers[str(k).strip()] = str(v)

    body_bytes = None
    raw_body = payload.get("body")
    if method in ("POST", "PUT", "PATCH", "DELETE") and raw_body not in (None, ""):
        if isinstance(raw_body, (dict, list)):
            body_bytes = json.dumps(raw_body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        else:
            body_bytes = str(raw_body).encode("utf-8")
            if str(raw_body).strip().startswith(("{", "[")):
                req_headers.setdefault("Content-Type", "application/json")

    req = urllib.request.Request(url, data=body_bytes, headers=req_headers, method=method)
    t0 = time.monotonic()
    status_code = 0
    reason = ""
    resp_headers: Dict[str, str] = {}
    body_text = ""

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            status_code = int(resp.status)
            reason = str(getattr(resp, "reason", "OK"))
            resp_headers = dict(resp.headers.items())
            raw = resp.read(250_000)
            body_text = raw.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as he:
        status_code = int(he.code)
        reason = str(he.reason)
        resp_headers = dict(he.headers.items()) if he.headers else {}
        try:
            body_text = he.read(250_000).decode("utf-8", errors="replace")
        except Exception:
            body_text = ""
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "url": url,
            "method": method,
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "error": str(exc),
        }

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    # Pretty-format JSON response bodies automatically
    pretty_body = body_text
    is_json = False
    try:
        parsed = json.loads(body_text)
        pretty_body = json.dumps(parsed, indent=2, ensure_ascii=False)
        is_json = True
    except Exception:
        pass

    headers_lower = {k.lower(): v for k, v in resp_headers.items()}
    security = _grade_security_headers(headers_lower, is_https=url.lower().startswith("https://"))

    return {
        "ok": True,
        "url": url,
        "method": method,
        "status_code": status_code,
        "reason": reason,
        "elapsed_ms": elapsed_ms,
        "size_bytes": len(body_text.encode("utf-8")),
        "is_json": is_json,
        "headers": resp_headers,
        "body": pretty_body[:60_000],
        "security": security,
    }
