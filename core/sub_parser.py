from __future__ import annotations

import base64
import json
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import yaml


def parse_subscription_payload(payload: bytes, fallback_name: str = "node") -> tuple[list[dict[str, Any]], dict[str, Any]]:
    text = _decode_payload(payload)

    proxies = _parse_as_clash_yaml(text, fallback_name)
    if proxies:
        return proxies, {"format": "clash_yaml", "count": len(proxies)}

    decoded = _try_decode_base64_text(text)
    if decoded:
        proxies = _parse_as_clash_yaml(decoded, fallback_name)
        if proxies:
            return proxies, {"format": "base64_clash_yaml", "count": len(proxies)}

    line_candidates = [text]
    if decoded and decoded != text:
        line_candidates.insert(0, decoded)

    best: list[dict[str, Any]] = []
    best_fmt = "uri_lines"
    for i, candidate in enumerate(line_candidates):
        rows = _parse_uri_lines(candidate, fallback_name)
        if len(rows) > len(best):
            best = rows
            best_fmt = "base64_uri_lines" if i == 0 and decoded else "uri_lines"

    return best, {"format": best_fmt, "count": len(best)}


def _decode_payload(payload: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
        try:
            return payload.decode(enc)
        except UnicodeDecodeError:
            continue
    return payload.decode("utf-8", errors="ignore")


def _parse_as_clash_yaml(text: str, fallback_name: str) -> list[dict[str, Any]]:
    try:
        doc = yaml.safe_load(text)
    except Exception:
        return []
    if not isinstance(doc, dict):
        return []

    raw = doc.get("proxies")
    if not isinstance(raw, list):
        return []

    proxies: list[dict[str, Any]] = []
    seq = 1
    for item in raw:
        if not isinstance(item, dict):
            continue
        p = dict(item)
        if "type" not in p and "protocol" in p:
            p["type"] = str(p.get("protocol", "")).strip()
        if not p.get("name"):
            p["name"] = f"{fallback_name}_{seq}"
            seq += 1
        p["name"] = str(p["name"])
        if "port" in p:
            p["port"] = _to_int(p.get("port"))
        proxies.append(p)
    return proxies


def _parse_uri_lines(text: str, fallback_name: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seq = 1

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "://" not in line:
            continue

        if " #" in line:
            line = line.split(" #", 1)[0].strip()

        parsed = _parse_one_uri(line)
        if not parsed:
            continue
        if not parsed.get("name"):
            parsed["name"] = f"{fallback_name}_{seq}"
            seq += 1
        rows.append(parsed)

    return rows


def _parse_one_uri(line: str) -> dict[str, Any] | None:
    scheme = line.split("://", 1)[0].lower()
    if scheme == "ss":
        return _parse_ss(line)
    if scheme == "vmess":
        return _parse_vmess(line)
    if scheme == "trojan":
        return _parse_trojan(line)
    if scheme == "vless":
        return _parse_vless(line)
    return None


def _parse_ss(uri: str) -> dict[str, Any] | None:
    # Supports both forms:
    # 1) ss://BASE64(method:password@server:port)#name
    # 2) ss://BASE64(method:password)@server:port#name
    try:
        body = uri[len("ss://") :]
        fragment = ""
        if "#" in body:
            body, fragment = body.split("#", 1)
        name = unquote(fragment) if fragment else ""

        plugin = ""
        if "?" in body:
            body, query = body.split("?", 1)
            plugin = unquote(parse_qs(query).get("plugin", [""])[0])

        if "@" in body:
            userinfo, hostport = body.rsplit("@", 1)
            decoded_userinfo = _try_decode_base64_text(userinfo) or userinfo
            if ":" not in decoded_userinfo:
                return None
            cipher, password = decoded_userinfo.split(":", 1)
            server, port = _split_hostport(hostport)
        else:
            decoded = _try_decode_base64_text(body)
            if not decoded or "@" not in decoded or ":" not in decoded:
                return None
            method_pwd, hostport = decoded.rsplit("@", 1)
            if ":" not in method_pwd:
                return None
            cipher, password = method_pwd.split(":", 1)
            server, port = _split_hostport(hostport)

        proxy = {
            "name": name,
            "type": "ss",
            "server": server,
            "port": _to_int(port),
            "cipher": cipher,
            "password": password,
            "udp": True,
        }
        if plugin:
            proxy["plugin"] = plugin.split(";", 1)[0]
            proxy["plugin-opts"] = {"raw": plugin}
        return proxy
    except Exception:
        return None


def _parse_vmess(uri: str) -> dict[str, Any] | None:
    try:
        raw = uri[len("vmess://") :].strip()
        decoded = _try_decode_base64_text(raw)
        if not decoded:
            return None
        data = json.loads(decoded)
        if not isinstance(data, dict):
            return None

        host = str(data.get("add", "")).strip()
        if not host:
            return None

        network = str(data.get("net", "tcp")).strip() or "tcp"
        tls_val = str(data.get("tls", "")).strip().lower()

        proxy: dict[str, Any] = {
            "name": str(data.get("ps", "")),
            "type": "vmess",
            "server": host,
            "port": _to_int(data.get("port", 0)),
            "uuid": str(data.get("id", "")),
            "alterId": _to_int(data.get("aid", 0)),
            "cipher": str(data.get("scy", "auto")) or "auto",
            "network": network,
            "udp": True,
        }

        if tls_val in ("tls", "1", "true"):
            proxy["tls"] = True

        host_header = str(data.get("host", "")).strip()
        path = str(data.get("path", "")).strip()
        if network == "ws" and (host_header or path):
            proxy["ws-opts"] = {"path": path or "/", "headers": {"Host": host_header} if host_header else {}}

        sni = str(data.get("sni", "")).strip()
        if sni:
            proxy["servername"] = sni

        return proxy
    except Exception:
        return None


def _parse_trojan(uri: str) -> dict[str, Any] | None:
    try:
        u = urlparse(uri)
        if not u.hostname or not u.port:
            return None

        q = parse_qs(u.query)
        security = str(q.get("security", [""])[0]).strip().lower()
        sni = str(q.get("sni", q.get("peer", [""]))[0]).strip()

        proxy: dict[str, Any] = {
            "name": unquote(u.fragment) if u.fragment else "",
            "type": "trojan",
            "server": u.hostname,
            "port": _to_int(u.port),
            "password": unquote(u.username or ""),
            "udp": True,
        }

        if security in ("tls", ""):
            proxy["tls"] = True
        if sni:
            proxy["sni"] = sni

        net = str(q.get("type", [""])[0]).strip().lower()
        if net == "ws":
            path = str(q.get("path", ["/"])[0])
            host = str(q.get("host", [""])[0])
            proxy["network"] = "ws"
            proxy["ws-opts"] = {"path": path, "headers": {"Host": host} if host else {}}

        if str(q.get("allowInsecure", ["0"])[0]) in ("1", "true"):
            proxy["skip-cert-verify"] = True

        return proxy
    except Exception:
        return None


def _parse_vless(uri: str) -> dict[str, Any] | None:
    try:
        u = urlparse(uri)
        if not u.hostname or not u.port:
            return None

        q = parse_qs(u.query)
        proxy: dict[str, Any] = {
            "name": unquote(u.fragment) if u.fragment else "",
            "type": "vless",
            "server": u.hostname,
            "port": _to_int(u.port),
            "uuid": unquote(u.username or ""),
            "udp": True,
        }

        flow = str(q.get("flow", [""])[0]).strip()
        if flow:
            proxy["flow"] = flow

        security = str(q.get("security", [""])[0]).strip().lower()
        if security in ("tls", "reality"):
            proxy["tls"] = True

        sni = str(q.get("sni", [""])[0]).strip()
        if sni:
            proxy["servername"] = sni

        net = str(q.get("type", [""])[0]).strip().lower()
        if net:
            proxy["network"] = net

        if net == "ws":
            path = str(q.get("path", ["/"])[0])
            host = str(q.get("host", [""])[0])
            proxy["ws-opts"] = {"path": path, "headers": {"Host": host} if host else {}}

        return proxy
    except Exception:
        return None


def _split_hostport(s: str) -> tuple[str, int]:
    if s.startswith("[") and "]" in s:
        host, port_text = s.rsplit(":", 1)
        return host.strip("[]"), _to_int(port_text)
    host, port_text = s.rsplit(":", 1)
    return host, _to_int(port_text)


def _to_int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except Exception:
        return default


def _try_decode_base64_text(text: str) -> str:
    raw = text.strip()
    if not raw:
        return ""

    compact = "".join(raw.split())
    candidates = [compact]
    if "-" in compact or "_" in compact:
        candidates.append(compact.replace("-", "+").replace("_", "/"))

    for c in candidates:
        pad = (-len(c)) % 4
        sample = c + ("=" * pad)
        try:
            decoded = base64.b64decode(sample)
        except Exception:
            continue
        out = decoded.decode("utf-8", errors="ignore").strip()
        if _looks_like_text(out):
            return out
    return ""


def _looks_like_text(s: str) -> bool:
    if not s:
        return False
    if any(token in s for token in ("://", "proxies:", "{", "}")):
        return True
    printable = sum(1 for ch in s if ch.isprintable() or ch in "\r\n\t")
    return printable / max(len(s), 1) > 0.9
