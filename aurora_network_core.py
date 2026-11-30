"""Pure-Python networking, anti-DPI bypass, proxy relay, and YouTube InnerTube helpers.

Ported and adapted from ytm-rs (innertube.rs, proxy.rs, stream.rs, ytmapi.rs)
for Aurora Music Player so search, catalogs, radio, and audio streaming work
reliably without a VPN.
"""

from collections import OrderedDict
import base64
import ipaddress
import json
import logging
import os
import re
import selectors
import socket
from socketserver import ThreadingMixIn
import ssl
import sys
import threading
import time
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

try:
    import requests
except ImportError:
    requests = None

try:
    from http.server import BaseHTTPRequestHandler, HTTPServer
except ImportError:
    BaseHTTPRequestHandler = object
    HTTPServer = object


logger = logging.getLogger("aurora")


# ---------------------------------------------------------------------------
# GoogleVideo second-host CDN failover & HLS manifest parsers (ytm-rs)
# ---------------------------------------------------------------------------

def googlevideo_second_host(url):
    """Return the fallback googlevideo CDN host URL if available, else None.

    Mirrors ytm-rs `stream::second_host`: every googlevideo URL names a backup
    cluster in `mn=cluster1,cluster2` (query or HLS path `/mn/.../`) and
    `fvip=<server>`. Rewriting to `rr{fvip}---{cluster2}.googlevideo.com`
    switches away from stalled or ISP-throttled GGC nodes.
    """
    text = str(url or "").strip()
    if not text:
        return None
    try:
        parsed = urlsplit(text)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if not host.endswith(".googlevideo.com"):
        return None

    path, _, query = text.partition("?")

    def _param(name):
        prefix = f"{name}="
        if query:
            for part in query.split("&"):
                if part.startswith(prefix):
                    return part[len(prefix):]
        segments = path.split("/")
        for idx, seg in enumerate(segments):
            if seg == name and idx + 1 < len(segments):
                return segments[idx + 1]
        return None

    mn_raw = _param("mn")
    fvip_raw = _param("fvip")
    if not mn_raw or not fvip_raw:
        return None
    mn = mn_raw.replace("%2C", ",").replace("%2c", ",")
    parts = mn.split(",")
    if len(parts) < 2:
        return None
    cluster = parts[1].strip()
    server = fvip_raw.strip()
    if (not cluster.startswith("sn-")
            or not all(c.isalnum() or c == "-" for c in cluster)
            or not server.isdigit()):
        return None

    next_host = f"rr{server}---{cluster}.googlevideo.com"
    if next_host == host:
        return None
    return text.replace(f"//{host}", f"//{next_host}", 1)


def parse_hls_audio_playlist(master_text, group_id="234"):
    """Extract the audio rendition URI from an HLS master playlist.

    Prefers `GROUP-ID="<group_id>"` (itag 234 AAC-LC in visionOS HLS), then
    falls back to group `"140"` or any `TYPE=AUDIO` URI (excluding 233 HE-AAC if
    a better one exists).
    """
    text = str(master_text or "")
    if not text:
        return None

    candidates = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line.startswith("#EXT-X-MEDIA:") or "TYPE=AUDIO" not in line:
            continue
        m_uri = re.search(r'URI="([^"]+)"', line)
        if not m_uri:
            continue
        uri = m_uri.group(1).strip()
        if not uri:
            continue
        m_grp = re.search(r'GROUP-ID="([^"]*)"', line)
        grp = m_grp.group(1) if m_grp else ""
        candidates.append((grp, uri))

    for grp, uri in candidates:
        if grp == str(group_id):
            return uri
    for grp, uri in candidates:
        if grp == "140":
            return uri
    for grp, uri in candidates:
        if grp != "233":
            return uri
    return candidates[0][1] if candidates else None


def parse_hls_media_segments(media_text, base_url=""):
    """Parse HLS media playlist into ([(start_sec, url), ...], total_duration_s)."""
    segments = []
    seen_init = set()
    elapsed = 0.0
    next_dur = 0.0
    for raw_line in str(media_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#EXT-X-MAP:"):
            m_uri = re.search(r'URI=["\']([^"\']+)["\']', line)
            if m_uri:
                init_url = m_uri.group(1).strip()
                if base_url:
                    init_url = urljoin(base_url, init_url)
                if init_url and init_url not in seen_init:
                    seen_init.add(init_url)
                    segments.append((0.0, init_url))
            continue
        if line.startswith("#EXTINF:"):
            raw_dur = line[len("#EXTINF:"):].split(",", 1)[0].strip()
            try:
                parsed_dur = float(raw_dur)
                next_dur = parsed_dur if parsed_dur >= 0 else 0.0
            except (TypeError, ValueError):
                next_dur = 0.0
            continue
        if line.startswith("#"):
            continue
        seg_url = urljoin(base_url, line) if base_url else line
        segments.append((round(elapsed, 6), seg_url))
        elapsed += next_dur
        next_dur = 0.0
    return segments, round(elapsed, 6)


# ---------------------------------------------------------------------------
# Proxy parsing, redaction, Windows/env system detection & SOCKS5 (ytm-rs)
# ---------------------------------------------------------------------------

class ProxyConfigError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


_DEFAULT_PROXY_PORTS = {
    "http": 80,
    "https": 443,
    "socks5": 1080,
    "socks5h": 1080,
}


def parse_proxy_url(raw):
    """Validate and normalize a proxy URL (`http`, `https`, `socks5`, `socks5h`)."""
    text = str(raw or "").strip()
    if not text:
        raise ProxyConfigError("not_an_address", "Укажи адрес прокси, например 127.0.0.1:10808 или socks5://127.0.0.1:1080.")
    if any(ch.isspace() for ch in text):
        raise ProxyConfigError("not_an_address", "Адрес прокси не должен содержать пробелы.")
    full = text if "://" in text else f"http://{text}"
    try:
        parsed = urlsplit(full)
    except ValueError as err:
        raise ProxyConfigError("not_an_address", "Некорректный формат адреса прокси.") from err

    scheme = (parsed.scheme or "").lower()
    if scheme not in _DEFAULT_PROXY_PORTS:
        raise ProxyConfigError("scheme", "Поддерживаются только прокси http://, https://, socks5:// или socks5h://.")

    host = (parsed.hostname or "").strip()
    if not host:
        # Distinguish "http://" (empty netloc) vs "socks5://"
        if not parsed.netloc:
            raise ProxyConfigError("no_host", "В адресе прокси не указан хост.")
        raise ProxyConfigError("no_host", "В адресе прокси не указан хост.")

    try:
        port = parsed.port
    except ValueError as err:
        raise ProxyConfigError("no_port", "Некорректный номер порта прокси.") from err
    if port is None:
        port = _DEFAULT_PROXY_PORTS.get(scheme)
    if not port or not (1 <= int(port) <= 65535):
        raise ProxyConfigError("no_port", "Порт прокси должен быть от 1 до 65535.")

    host_fmt = f"[{host}]" if ":" in host and not host.startswith("[") else host
    auth = ""
    if parsed.username is not None and parsed.username != "":
        u = quote(unquote(parsed.username), safe="")
        if parsed.password is not None:
            p = quote(unquote(parsed.password), safe="")
            auth = f"{u}:{p}@"
        else:
            auth = f"{u}@"
    return f"{scheme}://{auth}{host_fmt}:{int(port)}"


def redact_proxy_url(raw):
    """Return proxy URL with password masked as •••."""
    try:
        parsed = urlsplit(parse_proxy_url(raw))
    except ProxyConfigError:
        return str(raw or "")
    host = parsed.hostname or ""
    host_fmt = f"[{host}]" if ":" in host else host
    port = parsed.port or _DEFAULT_PROXY_PORTS.get(parsed.scheme, 8080)
    if parsed.username:
        user = unquote(parsed.username)
        auth = f"{user}:•••@" if parsed.password is not None else f"{user}@"
    else:
        auth = ""
    return f"{parsed.scheme}://{auth}{host_fmt}:{port}"


def _windows_internet_proxy():
    if sys.platform != "win32":
        return None
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            if not enabled:
                return None
            server, _ = winreg.QueryValueEx(key, "ProxyServer")
            server = str(server or "").strip()
            if not server:
                return None
            if "=" in server:
                mapping = {}
                for part in server.split(";"):
                    if "=" in part:
                        k, v = part.split("=", 1)
                        mapping[k.strip().lower()] = v.strip()
                if "https" in mapping:
                    addr = f"http://{mapping['https']}"
                elif "http" in mapping:
                    addr = f"http://{mapping['http']}"
                elif "socks" in mapping:
                    addr = f"socks5://{mapping['socks']}"
                else:
                    return None
            else:
                addr = f"http://{server}"
            return parse_proxy_url(addr)
    except Exception:
        return None


def detect_system_proxy(ignore_port=None):
    """Detect active system proxy from Windows registry or environment variables."""
    win_proxy = _windows_internet_proxy()
    if win_proxy:
        return win_proxy

    for var in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        raw = os.environ.get(var, "").strip()
        if not raw:
            continue
        try:
            normalized = parse_proxy_url(raw)
            if ignore_port:
                parsed = urlsplit(normalized)
                if parsed.hostname in ("127.0.0.1", "localhost") and parsed.port == int(ignore_port):
                    continue
            return normalized
        except ProxyConfigError:
            continue
    return None


def build_socks5_connect_packet(host, port):
    """Build RFC 1928 SOCKS5 CONNECT request packet for IPv4, IPv6, or hostname."""
    clean_host = str(host or "").strip()
    if clean_host.startswith("[") and clean_host.endswith("]"):
        clean_host = clean_host[1:-1]

    pkt = bytearray(b"\x05\x01\x00")
    try:
        ip_obj = ipaddress.ip_address(clean_host)
        if ip_obj.version == 4:
            pkt.append(1)
            pkt.extend(ip_obj.packed)
        else:
            pkt.append(4)
            pkt.extend(ip_obj.packed)
    except ValueError:
        host_bytes = clean_host.encode("idna")
        if len(host_bytes) > 255:
            raise ValueError("Hostname too long for SOCKS5")
        pkt.append(3)
        pkt.append(len(host_bytes))
        pkt.extend(host_bytes)

    pkt.extend(int(port).to_bytes(2, "big"))
    return bytes(pkt)


# ---------------------------------------------------------------------------
# DNS-over-HTTPS (DoH) resolver & DPI-sensitive host classification
# ---------------------------------------------------------------------------

_DPI_SENSITIVE_SUFFIXES = (
    "youtube.com",
    "youtu.be",
    "youtubei.googleapis.com",
    "googlevideo.com",
    "ytimg.com",
    "ggpht.com",
    "youtube-nocookie.com",
    "soundcloud.com",
    "sndcdn.com",
)


def is_dpi_sensitive_host(host):
    clean = str(host or "").strip().lower().rstrip(".")
    if not clean:
        return False
    return any(clean == suffix or clean.endswith("." + suffix) for suffix in _DPI_SENSITIVE_SUFFIXES)


class DoHResolver:
    """Thread-safe DNS-over-HTTPS resolver using direct DoH endpoints (1.1.1.1 / 8.8.8.8)."""

    ENDPOINTS = (
        "https://1.1.1.1/dns-query?name={name}&type=A",
        "https://8.8.8.8/resolve?name={name}&type=A",
    )

    def __init__(self):
        self._lock = threading.Lock()
        self._cache = {}  # host -> (expires_monotonic, [ip_str, ...])

    def resolve_ipv4(self, host, timeout=2.0):
        clean = str(host or "").strip().lower().rstrip(".")
        if not clean:
            return []
        try:
            ipaddress.ip_address(clean)
            return [clean]
        except ValueError:
            pass

        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(clean)
            if cached and cached[0] > now and cached[1]:
                return list(cached[1])

        ips = []
        ttl = 300
        for tmpl in self.ENDPOINTS:
            url = tmpl.format(name=quote(clean, safe=""))
            try:
                req = Request(
                    url,
                    headers={
                        "Accept": "application/dns-json",
                        "User-Agent": "AuroraMusicPlayer/1.0",
                    },
                )
                with urlopen(req, timeout=timeout) as resp:
                    if getattr(resp, "status", 200) != 200:
                        continue
                    payload = json.loads(resp.read(65536).decode("utf-8", errors="replace"))
                answers = payload.get("Answer") or []
                found = []
                min_ttl = 300
                for ans in answers:
                    if isinstance(ans, dict) and ans.get("type") == 1:
                        data = str(ans.get("data") or "").strip()
                        try:
                            ip_obj = ipaddress.ip_address(data)
                            if ip_obj.version == 4 and not ip_obj.is_unspecified:
                                found.append(data)
                                ans_ttl = int(ans.get("TTL") or 300)
                                min_ttl = max(30, min(min_ttl, ans_ttl))
                        except ValueError:
                            continue
                if found:
                    ips = found
                    ttl = min_ttl
                    break
            except Exception:
                continue

        if ips:
            with self._lock:
                self._cache[clean] = (time.monotonic() + ttl, list(ips))
                if len(self._cache) > 512:
                    oldest = min(self._cache, key=lambda k: self._cache[k][0])
                    self._cache.pop(oldest, None)
        return ips


# ---------------------------------------------------------------------------
# Local Loopback HTTP/CONNECT Relay: Anti-DPI TLS fragmentation + SOCKS5/HTTP
# ---------------------------------------------------------------------------

def _recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Unexpected EOF")
        buf.extend(chunk)
    return bytes(buf)


def _recv_until_headers_end(sock, max_bytes=16384):
    buf = bytearray()
    while b"\r\n\r\n" not in buf:
        if len(buf) >= max_bytes:
            raise ValueError("HTTP proxy headers too large")
        chunk = sock.recv(1024)
        if not chunk:
            raise ConnectionError("Proxy closed connection before headers completed")
        buf.extend(chunk)
    idx = buf.index(b"\r\n\r\n") + 4
    return bytes(buf[:idx]), bytes(buf[idx:])


def _socks5_tunnel(upstream_proxy, target_host, target_port, timeout=10.0):
    parsed = urlsplit(upstream_proxy)
    phost = parsed.hostname
    pport = parsed.port or 1080
    sock = socket.create_connection((phost, pport), timeout=timeout)
    try:
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        has_auth = bool(parsed.username)
        sock.sendall(b"\x05\x02\x00\x02" if has_auth else b"\x05\x01\x00")
        ver, method = _recv_exact(sock, 2)
        if ver != 5:
            raise ConnectionError("Invalid SOCKS5 version")
        if method == 2:
            if not has_auth:
                raise ConnectionError("SOCKS5 proxy requires authentication")
            user = unquote(parsed.username or "").encode("utf-8")
            password = unquote(parsed.password or "").encode("utf-8")
            if len(user) > 255 or len(password) > 255:
                raise ConnectionError("SOCKS5 credentials too long")
            sock.sendall(bytes([1, len(user)]) + user + bytes([len(password)]) + password)
            auth_ver, status = _recv_exact(sock, 2)
            if auth_ver != 1 or status != 0:
                raise PermissionError("SOCKS5 proxy rejected username or password")
        elif method != 0:
            raise ConnectionError("Unsupported SOCKS5 auth method")

        sock.sendall(build_socks5_connect_packet(target_host, target_port))
        head = _recv_exact(sock, 4)
        if head[1] != 0:
            raise ConnectionError(f"SOCKS5 connect failed (code {head[1]})")
        atyp = head[3]
        if atyp == 1:
            _recv_exact(sock, 4 + 2)
        elif atyp == 4:
            _recv_exact(sock, 16 + 2)
        elif atyp == 3:
            alen = _recv_exact(sock, 1)[0]
            _recv_exact(sock, alen + 2)
        else:
            raise ConnectionError("Invalid SOCKS5 reply address type")
        return sock
    except Exception:
        sock.close()
        raise


def _http_connect_tunnel(upstream_proxy, target_host, target_port, timeout=10.0):
    parsed = urlsplit(upstream_proxy)
    phost = parsed.hostname
    pport = parsed.port or (443 if parsed.scheme == "https" else 80)
    raw_sock = socket.create_connection((phost, pport), timeout=timeout)
    sock = raw_sock
    try:
        if parsed.scheme == "https":
            ctx = ssl.create_default_context()
            sock = ctx.wrap_socket(raw_sock, server_hostname=phost)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        host_hdr = f"[{target_host}]" if ":" in target_host else target_host
        lines = [
            f"CONNECT {host_hdr}:{int(target_port)} HTTP/1.1",
            f"Host: {host_hdr}:{int(target_port)}",
            "Proxy-Connection: keep-alive",
        ]
        if parsed.username:
            user = unquote(parsed.username or "")
            password = unquote(parsed.password or "")
            token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
            lines.append(f"Proxy-Authorization: Basic {token}")
        req_bytes = ("\r\n".join(lines) + "\r\n\r\n").encode("ascii")
        sock.sendall(req_bytes)
        resp_head, leftover = _recv_until_headers_end(sock)
        status_line = resp_head.split(b"\r\n", 1)[0].decode("latin-1", errors="replace")
        parts = status_line.split()
        if len(parts) < 2 or parts[1] != "200":
            raise ConnectionError(f"HTTP proxy refused CONNECT: {status_line}")
        return sock, leftover
    except Exception:
        try:
            sock.close()
        except Exception:
            pass
        raise


def send_tls_client_hello_fragmented(upstream_sock, first_packet, chunk_size=3, delay_s=0.002):
    """Split a TLS ClientHello record across tiny TCP segments to evade passive SNI DPI.

    Passive ISP DPI inspects the first TCP payload packet for the TLS SNI
    extension (`0x16 0x03 ...`). Splitting the ClientHello into tiny `TCP_NODELAY`
    segments forces the DPI to fail SNI extraction while the destination TLS stack
    reassembles the stream normally.
    """
    if not first_packet:
        return
    try:
        upstream_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    is_tls_handshake = len(first_packet) >= 6 and first_packet[0] == 0x16 and first_packet[1] == 0x03
    if not is_tls_handshake:
        upstream_sock.sendall(first_packet)
        return

    # Send record header (2 bytes) + tiny slices across the ClientHello body so SNI is split
    total = len(first_packet)
    # Fragment first ~128 bytes tightly (covering record header + ClientHello + SNI), then send remainder
    split_limit = min(total, 180)
    idx = 0
    step = max(2, int(chunk_size))
    # Always split inside the 5-byte TLS record header first (e.g., 2 bytes)
    first_cut = min(2, total)
    upstream_sock.sendall(first_packet[:first_cut])
    idx = first_cut
    if delay_s > 0 and idx < total:
        time.sleep(delay_s)

    while idx < split_limit:
        nxt = min(idx + step, split_limit)
        upstream_sock.sendall(first_packet[idx:nxt])
        idx = nxt
        if delay_s > 0 and idx < total:
            time.sleep(delay_s)

    if idx < total:
        upstream_sock.sendall(first_packet[idx:])


class _ThreadingRelayServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class LocalNetworkRelay:
    """Local HTTP/CONNECT proxy on 127.0.0.1 supporting DPI TLS fragmentation and SOCKS5/HTTP upstreams."""

    def __init__(self, doh_resolver=None):
        self._lock = threading.Lock()
        self._server = None
        self._port = 0
        self._doh = doh_resolver or DoHResolver()
        self._upstream_proxy = None
        self._use_dpi_bypass = False
        self._use_doh = True
        self._dpi_all_hosts = False

    def configure(self, upstream_proxy=None, use_dpi_bypass=False, use_doh=True, dpi_all_hosts=False):
        with self._lock:
            self._upstream_proxy = upstream_proxy
            self._use_dpi_bypass = bool(use_dpi_bypass)
            self._use_doh = bool(use_doh)
            self._dpi_all_hosts = bool(dpi_all_hosts)

    @property
    def port(self):
        return self._ensure_started()

    def proxy_url(self):
        return f"http://127.0.0.1:{self.port}"

    def _snapshot_config(self):
        with self._lock:
            return (self._upstream_proxy, self._use_dpi_bypass, self._use_doh, self._dpi_all_hosts)

    def _connect_direct(self, host, port, use_doh, timeout=8.0):
        clean_host = host.strip("[]")
        is_local = clean_host in ("127.0.0.1", "localhost", "::1")
        if use_doh and not is_local and is_dpi_sensitive_host(clean_host):
            ips = self._doh.resolve_ipv4(clean_host, timeout=2.0)
            for ip in ips:
                try:
                    sock = socket.create_connection((ip, int(port)), timeout=timeout)
                    try:
                        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    except OSError:
                        pass
                    return sock
                except OSError:
                    continue
        sock = socket.create_connection((clean_host, int(port)), timeout=timeout)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        return sock

    def open_upstream(self, host, port, timeout=10.0):
        upstream_proxy, use_dpi_bypass, use_doh, dpi_all_hosts = self._snapshot_config()
        clean_host = str(host or "").strip("[]")
        is_local = clean_host in ("127.0.0.1", "localhost", "::1")
        if upstream_proxy and not is_local:
            parsed = urlsplit(upstream_proxy)
            if parsed.scheme in ("socks5", "socks5h"):
                return _socks5_tunnel(upstream_proxy, clean_host, int(port), timeout=timeout), b"", False
            return _http_connect_tunnel(upstream_proxy, clean_host, int(port), timeout=timeout) + (False,)

        sock = self._connect_direct(clean_host, int(port), use_doh=use_doh, timeout=timeout)
        should_fragment = (
            use_dpi_bypass
            and not is_local
            and (dpi_all_hosts or is_dpi_sensitive_host(clean_host))
        )
        return sock, b"", should_fragment

    def _ensure_started(self):
        with self._lock:
            if self._server is not None:
                return self._port
            relay_ref = self

            class RelayHandler(BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, format_str, *args):
                    return

                def do_CONNECT(self):
                    target = str(self.path or "").strip()
                    if ":" not in target:
                        self.send_error(400, "Bad CONNECT target")
                        return
                    if target.startswith("[") and "]:" in target:
                        host, port_str = target.rsplit(":", 1)
                    else:
                        host, port_str = target.rsplit(":", 1)
                    try:
                        port = int(port_str)
                    except ValueError:
                        self.send_error(400, "Invalid port")
                        return

                    try:
                        upstream, leftover, should_fragment = relay_ref.open_upstream(host, port, timeout=10.0)
                    except Exception as err:
                        self.send_response(502)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        logger.debug("Relay CONNECT %s failed: %s", target, err)
                        return

                    try:
                        self.wfile.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                        self.wfile.flush()
                        client_sock = self.connection
                        if leftover:
                            client_sock.sendall(leftover)
                        self._tunnel(client_sock, upstream, fragment_first_tls=should_fragment)
                    except Exception:
                        pass
                    finally:
                        try:
                            upstream.close()
                        except Exception:
                            pass

                def _tunnel(self, client_sock, upstream_sock, fragment_first_tls=False):
                    client_sock.setblocking(False)
                    upstream_sock.setblocking(False)
                    sel = selectors.DefaultSelector()
                    sel.register(client_sock, selectors.EVENT_READ, data="c2u")
                    sel.register(upstream_sock, selectors.EVENT_READ, data="u2c")
                    first_c2u = True
                    try:
                        while True:
                            events = sel.select(timeout=60.0)
                            if not events:
                                break
                            for key, _ in events:
                                direction = key.data
                                if direction == "c2u":
                                    try:
                                        data = client_sock.recv(65536)
                                    except (BlockingIOError, InterruptedError):
                                        continue
                                    except OSError:
                                        return
                                    if not data:
                                        return
                                    if first_c2u and fragment_first_tls:
                                        first_c2u = False
                                        upstream_sock.setblocking(True)
                                        send_tls_client_hello_fragmented(upstream_sock, data)
                                        upstream_sock.setblocking(False)
                                    else:
                                        first_c2u = False
                                        upstream_sock.setblocking(True)
                                        upstream_sock.sendall(data)
                                        upstream_sock.setblocking(False)
                                else:
                                    try:
                                        data = upstream_sock.recv(65536)
                                    except (BlockingIOError, InterruptedError):
                                        continue
                                    except OSError:
                                        return
                                    if not data:
                                        return
                                    client_sock.setblocking(True)
                                    client_sock.sendall(data)
                                    client_sock.setblocking(False)
                    finally:
                        sel.close()

                def _handle_plain_http(self):
                    if requests is None:
                        self.send_error(501, "requests unavailable")
                        return
                    try:
                        clen = int(self.headers.get("Content-Length") or 0)
                    except ValueError:
                        clen = 0
                    body = self.rfile.read(clen) if clen > 0 else None
                    hdrs = {
                        k: v for k, v in self.headers.items()
                        if k.lower() not in ("proxy-connection", "connection", "keep-alive", "host")
                    }
                    upstream_proxy, _, _, _ = relay_ref._snapshot_config()
                    proxies = {"http": upstream_proxy, "https": upstream_proxy} if upstream_proxy else {"http": None, "https": None}
                    try:
                        resp = requests.request(
                            self.command,
                            self.path,
                            headers=hdrs,
                            data=body,
                            proxies=proxies,
                            timeout=(8.0, 20.0),
                            allow_redirects=False,
                        )
                        self.send_response(resp.status_code)
                        for k, v in resp.headers.items():
                            if k.lower() not in ("transfer-encoding", "connection", "content-encoding", "content-length"):
                                self.send_header(k, v)
                        content = resp.content or b""
                        self.send_header("Content-Length", str(len(content)))
                        self.end_headers()
                        if content and self.command != "HEAD":
                            self.wfile.write(content)
                    except Exception:
                        self.send_response(502)
                        self.send_header("Content-Length", "0")
                        self.end_headers()

                def do_GET(self):
                    self._handle_plain_http()

                def do_POST(self):
                    self._handle_plain_http()

                def do_HEAD(self):
                    self._handle_plain_http()

            self._server = _ThreadingRelayServer(("127.0.0.1", 0), RelayHandler)
            self._port = self._server.server_port
            t = threading.Thread(target=self._server.serve_forever, daemon=True)
            t.start()
            return self._port

    def close(self):
        with self._lock:
            srv = self._server
            self._server = None
            self._port = 0
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# NetworkManager: coordinates mode ("auto", "dpi_bypass", "system", "off", "custom")
# ---------------------------------------------------------------------------

NETWORK_MODES = ("auto", "dpi_bypass", "system", "off", "custom")


class NetworkManager:
    """Central network/proxy/DPI-bypass configuration for Aurora Music Player."""

    _instance = None
    _instance_lock = threading.Lock()

    def __init__(self):
        self._lock = threading.Lock()
        self.mode = "auto"
        self.custom_proxy = ""
        self.use_doh = True
        self._auto_dpi_triggered = False
        self._relay = LocalNetworkRelay()

    @classmethod
    def instance(cls):
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def configure(self, mode="auto", custom_proxy="", use_doh=True):
        mode = str(mode or "auto").strip().lower()
        if mode not in NETWORK_MODES:
            mode = "auto"
        with self._lock:
            self.mode = mode
            self.custom_proxy = str(custom_proxy or "").strip()
            self.use_doh = bool(use_doh)
            if mode != "auto":
                self._auto_dpi_triggered = False
            self._sync_relay_locked()

    def _resolve_upstream_locked(self):
        if self.mode == "custom" and self.custom_proxy:
            try:
                return parse_proxy_url(self.custom_proxy)
            except ProxyConfigError:
                return None
        if self.mode == "system":
            relay_port = self._relay._port or None
            return detect_system_proxy(ignore_port=relay_port)
        return None

    def _sync_relay_locked(self):
        upstream = self._resolve_upstream_locked()
        dpi_on = self.mode == "dpi_bypass" or (self.mode == "auto" and self._auto_dpi_triggered)
        self._relay.configure(
            upstream_proxy=upstream,
            use_dpi_bypass=dpi_on,
            use_doh=self.use_doh,
        )

    def mark_direct_failure(self, host=""):
        with self._lock:
            if self.mode == "auto" and not self._auto_dpi_triggered:
                if not host or is_dpi_sensitive_host(host):
                    self._auto_dpi_triggered = True
                    self._sync_relay_locked()
                    logger.info("Включён встроенный обход DPI/замедления для YouTube (%s).", host or "auto")
                    return True
        return False

    def is_dpi_bypass_active(self):
        with self._lock:
            return self.mode == "dpi_bypass" or (self.mode == "auto" and self._auto_dpi_triggered)

    def get_relay_url(self, force_dpi=False):
        with self._lock:
            if force_dpi and self.mode in ("auto", "dpi_bypass"):
                self._auto_dpi_triggered = True
            self._sync_relay_locked()
        return self._relay.proxy_url()

    def effective_proxy_url(self):
        """Return proxy URL for requests/yt-dlp, or '' for explicit direct, or None for default."""
        with self._lock:
            mode = self.mode
            upstream = self._resolve_upstream_locked()
            auto_dpi = self._auto_dpi_triggered
            self._sync_relay_locked()

        if mode == "off":
            return ""
        if mode == "dpi_bypass":
            return self._relay.proxy_url()
        if mode == "custom":
            if not upstream:
                return None
            # Route through local relay so SOCKS5 & authenticated HTTP work without PySocks
            parsed = urlsplit(upstream)
            if parsed.scheme in ("socks5", "socks5h") or parsed.username or parsed.password:
                return self._relay.proxy_url()
            return upstream
        if mode == "system":
            if not upstream:
                return None
            parsed = urlsplit(upstream)
            if parsed.scheme in ("socks5", "socks5h") or parsed.username or parsed.password:
                return self._relay.proxy_url()
            return upstream
        # mode == "auto"
        if auto_dpi:
            return self._relay.proxy_url()
        return None

    def apply_to_requests_session(self, session, force_relay=False):
        if session is None:
            return session
        proxy_url = self.get_relay_url(force_dpi=True) if force_relay else self.effective_proxy_url()
        if proxy_url == "":
            session.trust_env = False
            session.proxies = {}
        elif proxy_url:
            session.trust_env = False
            session.proxies = {"http": proxy_url, "https": proxy_url}
        else:
            session.trust_env = True
            session.proxies = {}
        return session

    def yt_dlp_proxy_options(self, force_relay=False):
        proxy_url = self.get_relay_url(force_dpi=True) if force_relay else self.effective_proxy_url()
        if proxy_url is None:
            return {}
        return {"proxy": proxy_url}

    def apply_to_qt_network_manager(self, qnam):
        if qnam is None:
            return
        try:
            from PyQt6.QtNetwork import QNetworkProxy
        except ImportError:
            return
        proxy_url = self.effective_proxy_url()
        if proxy_url == "":
            qnam.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
            return
        if not proxy_url:
            qnam.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.DefaultProxy))
            return
        parsed = urlsplit(proxy_url)
        host = parsed.hostname or "127.0.0.1"
        port = int(parsed.port or 8080)
        ptype = (
            QNetworkProxy.ProxyType.Socks5Proxy
            if parsed.scheme in ("socks5", "socks5h")
            else QNetworkProxy.ProxyType.HttpProxy
        )
        proxy = QNetworkProxy(ptype, host, port)
        if parsed.username:
            proxy.setUser(unquote(parsed.username))
        if parsed.password:
            proxy.setPassword(unquote(parsed.password))
        qnam.setProxy(proxy)

    def test_settings(self, mode=None, custom_proxy="", use_doh=True):
        """Test connectivity to YouTube APIs with candidate settings without mutating global state."""
        if requests is None:
            return False, "Библиотека requests не установлена.", 0

        test_mode = str(mode or self.mode).strip().lower()
        upstream = None
        if test_mode == "custom":
            try:
                upstream = parse_proxy_url(custom_proxy)
            except ProxyConfigError as err:
                return False, str(err), 0
        elif test_mode == "system":
            upstream = detect_system_proxy()

        relay = None
        proxies = None
        trust_env = True
        try:
            if test_mode == "off":
                trust_env = False
                proxies = {}
            elif test_mode == "dpi_bypass" or (upstream and (urlsplit(upstream).scheme.startswith("socks") or urlsplit(upstream).username)):
                relay = LocalNetworkRelay(doh_resolver=self._relay._doh)
                relay.configure(
                    upstream_proxy=upstream,
                    use_dpi_bypass=(test_mode == "dpi_bypass"),
                    use_doh=bool(use_doh),
                )
                rurl = relay.proxy_url()
                trust_env = False
                proxies = {"http": rurl, "https": rurl}
            elif upstream:
                trust_env = False
                proxies = {"http": upstream, "https": upstream}

            with requests.Session() as sess:
                sess.trust_env = trust_env
                if proxies is not None:
                    sess.proxies = proxies
                t0 = time.monotonic()
                resp = sess.post(
                    "https://youtubei.googleapis.com/youtubei/v1/visitor_id?prettyPrint=false",
                    json={"context": {"client": {"clientName": "WEB", "clientVersion": "2.20250101.00.00"}}},
                    timeout=(5.0, 6.0),
                )
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                if resp.status_code == 200:
                    return True, f"Подключение к YouTube работает ({elapsed_ms} мс).", elapsed_ms
                return False, f"Сервер ответил HTTP {resp.status_code}.", elapsed_ms
        except Exception as err:
            return False, f"Не удалось подключиться: {str(err)[:180]}", 0
        finally:
            if relay is not None:
                relay.close()


# ---------------------------------------------------------------------------
# YouTube InnerTube clients, visitorData, HLS fallback, search & radio
# ---------------------------------------------------------------------------

VISIONOS_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 15_7_3) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Safari/605.1.15"
IOS_PRODUCER_UA = "com.google.ios.youtubeproducer/0.147.945 (iPhone16,2; U; CPU iOS 18_3_2 like Mac OS X;)"
ANDROID_VR_UA = "com.google.android.apps.youtube.vr.pico/1.73.21 (Linux; U; Android 10; A8110 Build/QKQ1) gzip"
WEB_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
WEB_REMIX_CLIENT_VERSION = "1.20250401.01.00"
WEB_CLIENT_VERSION = "2.20250401.01.00"

INNERTUBE_CLIENTS = (
    {
        "key": "visionos",
        "id": "101",
        "version": "1.02",
        "ua": VISIONOS_UA,
        "client": {
            "clientName": "VISIONOS",
            "clientVersion": "1.02",
            "deviceMake": "Apple",
            "deviceModel": "RealityDevice17,1",
            "userAgent": VISIONOS_UA,
            "osName": "visionOS",
            "osVersion": "26.5.23O471",
            "hl": "en",
            "gl": "US",
        },
    },
    {
        "key": "ios_producer",
        "id": "92",
        "version": "0.147.945",
        "ua": IOS_PRODUCER_UA,
        "client": {
            "clientName": "IOS_PRODUCER",
            "clientVersion": "0.147.945",
            "deviceMake": "Apple",
            "deviceModel": "iPhone16,2",
            "userAgent": IOS_PRODUCER_UA,
            "osName": "iPhone",
            "osVersion": "18.3.2.22D82",
            "hl": "en",
            "gl": "US",
        },
    },
    {
        "key": "android_vr",
        "id": "28",
        "version": "1.73.21",
        "ua": ANDROID_VR_UA,
        "client": {
            "clientName": "ANDROID_VR",
            "clientVersion": "1.73.21",
            "deviceMake": "Pico",
            "deviceModel": "A8110",
            "userAgent": ANDROID_VR_UA,
            "osName": "Android",
            "osVersion": "10",
            "androidSdkVersion": 29,
            "hl": "en",
            "gl": "US",
        },
    },
    {
        "key": "android",
        "id": "3",
        "version": "20.10.38",
        "ua": "com.google.android.youtube/20.10.38 (Linux; U; Android 14) gzip",
        "client": {
            "clientName": "ANDROID",
            "clientVersion": "20.10.38",
            "androidSdkVersion": 34,
            "userAgent": "com.google.android.youtube/20.10.38 (Linux; U; Android 14) gzip",
            "osName": "Android",
            "osVersion": "14",
            "hl": "en",
            "gl": "US",
        },
    },
    {
        "key": "ios",
        "id": "5",
        "version": "20.10.4",
        "ua": "com.google.ios.youtube/20.10.4 (iPhone16,2; U; CPU iOS 18_3_2 like Mac OS X;)",
        "client": {
            "clientName": "IOS",
            "clientVersion": "20.10.4",
            "deviceMake": "Apple",
            "deviceModel": "iPhone16,2",
            "osName": "iPhone",
            "osVersion": "18.3.2.22D82",
            "hl": "en",
            "gl": "US",
        },
    },
)


_VISITOR_LOCK = threading.Lock()
_VISITOR_CACHE = {"value": "", "expires": 0.0}
_VISIONOS_HLS_PREF_LOCK = threading.Lock()
_VISIONOS_PREFER_HLS = False


def set_prefer_visionos_hls(enabled=True):
    global _VISIONOS_PREFER_HLS
    with _VISIONOS_HLS_PREF_LOCK:
        _VISIONOS_PREFER_HLS = bool(enabled)


def prefer_visionos_hls():
    with _VISIONOS_HLS_PREF_LOCK:
        return _VISIONOS_PREFER_HLS


def get_visitor_data(session=None, force_refresh=False, timeout=(2.5, 3.5)):
    """Fetch and cache anonymous YouTube visitorData via youtubei.googleapis.com."""
    now = time.monotonic()
    with _VISITOR_LOCK:
        if not force_refresh and _VISITOR_CACHE["value"] and _VISITOR_CACHE["expires"] > now:
            return _VISITOR_CACHE["value"]
    if requests is None:
        return ""

    own_session = False
    if session is None:
        session = requests.Session()
        NetworkManager.instance().apply_to_requests_session(session)
        own_session = True

    visitor = ""
    try:
        try:
            resp = session.post(
                "https://youtubei.googleapis.com/youtubei/v1/visitor_id?prettyPrint=false",
                json={"context": {"client": {"clientName": "WEB", "clientVersion": WEB_CLIENT_VERSION}}},
                headers={"User-Agent": WEB_UA, "Content-Type": "application/json"},
                timeout=timeout,
            )
            if resp.status_code == 200:
                data = resp.json()
                visitor = str((data.get("responseContext") or {}).get("visitorData") or "").strip()
        except Exception:
            pass

        if not visitor:
            try:
                resp = session.get(
                    "https://music.youtube.com/",
                    headers={"User-Agent": WEB_UA, "Cookie": "SOCS=CAISAiAD"},
                    timeout=timeout,
                )
                if resp.status_code == 200:
                    m_vis = re.search(r'"VISITOR_DATA"\s*:\s*"([^"]+)"', resp.text)
                    if m_vis:
                        visitor = m_vis.group(1).strip()
            except Exception:
                pass

        if visitor:
            with _VISITOR_LOCK:
                _VISITOR_CACHE["value"] = visitor
                _VISITOR_CACHE["expires"] = time.monotonic() + 12 * 3600
        return visitor
    finally:
        if own_session:
            try:
                session.close()
            except Exception:
                pass


def build_innertube_player_request(spec, video_id, visitor_data=""):
    """Build (headers, payload) for an InnerTube `/youtubei/v1/player` POST."""
    client = dict(spec["client"])
    if visitor_data:
        client["visitorData"] = visitor_data
    headers = {
        "User-Agent": spec["ua"],
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-YouTube-Client-Name": spec["id"],
        "X-YouTube-Client-Version": spec["version"],
        "Origin": "https://www.youtube.com",
    }
    if visitor_data:
        headers["X-Goog-Visitor-Id"] = visitor_data
    payload = {
        "context": {"client": client},
        "videoId": video_id,
        "playbackContext": {
            "contentPlaybackContext": {
                "html5Preference": "HTML5_PREF_WANTS",
            }
        },
        "contentCheckOk": True,
        "racyCheckOk": True,
    }
    return headers, payload


def extract_player_audio_candidates(data, ua, audio_quality="auto", avoid_format_id=""):
    """Extract sorted audio stream candidates + HLS manifest URL from InnerTube player JSON."""
    if not isinstance(data, dict):
        return [], "", {}
    status_obj = data.get("playabilityStatus") or {}
    if status_obj.get("status") != "OK":
        return [], "", status_obj

    streaming = data.get("streamingData") or {}
    hls_manifest_url = str(streaming.get("hlsManifestUrl") or "").strip()
    raw_fmts = list(streaming.get("adaptiveFormats") or []) + list(streaming.get("formats") or [])
    audio_candidates = []
    for fmt in raw_fmts:
        if not isinstance(fmt, dict):
            continue
        f_url = str(fmt.get("url") or "").strip()
        if not f_url.startswith(("https://", "http://")):
            continue
        itag = str(fmt.get("itag") or "")
        if avoid_format_id and itag == avoid_format_id:
            continue
        mime = str(fmt.get("mimeType") or "").lower()
        is_audio_only = mime.startswith("audio/")
        if not is_audio_only and itag != "18":
            continue
        ext = "m4a" if ("mp4" in mime and is_audio_only) else ("webm" if "webm" in mime else "mp4")
        bitrate = int(fmt.get("averageBitrate") or fmt.get("bitrate") or 0)
        clen_str = str(fmt.get("contentLength") or "").strip()
        clen = int(clen_str) if clen_str.isdigit() else None
        if audio_quality == "compatibility":
            rank = 300 if itag == "18" else (260 if itag == "140" else (200 if is_audio_only else 100))
        elif audio_quality == "economy":
            rank = 280 if itag in ("140", "250", "249") else (220 if itag == "18" else 150)
        elif audio_quality == "high":
            rank = 290 if itag == "251" else (275 if itag == "140" else (200 if is_audio_only else 120))
        else:
            rank = 295 if itag == "140" else (285 if itag == "251" else (240 if itag == "18" else (200 if is_audio_only else 100)))

        backup_url = googlevideo_second_host(f_url)
        audio_candidates.append((rank, bitrate, {
            "url": f_url,
            "backup_urls": [backup_url] if backup_url else [],
            "itag": itag,
            "ext": ext,
            "filesize": clen,
            "ua": ua,
        }))

    audio_candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return audio_candidates, hls_manifest_url, status_obj


def resolve_hls_segments_from_master(master_url, session, ua=VISIONOS_UA, timeout=(2.5, 4.0)):
    """Fetch HLS master -> audio itag 234 media playlist -> segment URL list."""
    if not master_url or session is None:
        return [], 0.0
    headers = {"User-Agent": ua, "Accept": "*/*"}
    resp = session.get(master_url, headers=headers, timeout=timeout)
    if resp.status_code >= 400:
        alt = googlevideo_second_host(master_url)
        if alt:
            resp = session.get(alt, headers=headers, timeout=timeout)
    if resp.status_code >= 400:
        return [], 0.0

    media_url = parse_hls_audio_playlist(resp.text, group_id="234")
    if not media_url:
        return [], 0.0
    media_url = urljoin(master_url, media_url)

    m_resp = session.get(media_url, headers=headers, timeout=timeout)
    if m_resp.status_code >= 400:
        alt_m = googlevideo_second_host(media_url)
        if alt_m:
            m_resp = session.get(alt_m, headers=headers, timeout=timeout)
    if m_resp.status_code >= 400:
        return [], 0.0

    segments, total_dur = parse_hls_media_segments(m_resp.text, base_url=media_url)
    return [u for _, u in segments], total_dur


def wrap_ytmusic_session(session, net_manager=None):
    """Wrap a requests.Session for ytmusicapi with proxy/DPI relay and googleapis fallback.

    When `music.youtube.com` is blocked, throttled, or serves a geo-stub without
    VPN, `/youtubei/v1/...` requests automatically fail over to
    `https://youtubei.googleapis.com/youtubei/v1/...` (and through the DPI
    bypass relay if direct connections reset).
    """
    if session is None:
        return None
    mgr = net_manager or NetworkManager.instance()
    mgr.apply_to_requests_session(session)
    if getattr(session, "_aurora_ytm_wrapped", False):
        return session
    session._aurora_ytm_wrapped = True
    orig_request = session.request

    def _is_non_json_stub(resp):
        ctype = str(resp.headers.get("Content-Type") or "").lower()
        if "json" in ctype:
            return False
        text = str(getattr(resp, "text", "") or "").lstrip()
        if text.startswith("{") or text.startswith("["):
            return False
        return "<html" in text[:400].lower() or "not available in your area" in text[:400].lower()

    def resilient_request(method, url, *args, **kwargs):
        url_str = str(url or "")
        kwargs.setdefault("timeout", (4.0, 8.0))
        try:
            resp = orig_request(method, url_str, *args, **kwargs)
            if "music.youtube.com/youtubei/v1/" in url_str and (resp.status_code >= 500 or _is_non_json_stub(resp)):
                alt_url = url_str.replace("https://music.youtube.com/youtubei/v1/", "https://youtubei.googleapis.com/youtubei/v1/", 1)
                return orig_request(method, alt_url, *args, **kwargs)
            return resp
        except Exception as primary_err:
            host = (urlsplit(url_str).hostname or "").lower()
            if "music.youtube.com/youtubei/v1/" in url_str:
                alt_url = url_str.replace("https://music.youtube.com/youtubei/v1/", "https://youtubei.googleapis.com/youtubei/v1/", 1)
                try:
                    return orig_request(method, alt_url, *args, **kwargs)
                except Exception:
                    pass
            if mgr.mark_direct_failure(host):
                mgr.apply_to_requests_session(session, force_relay=True)
                target_url = (
                    url_str.replace("https://music.youtube.com/youtubei/v1/", "https://youtubei.googleapis.com/youtubei/v1/", 1)
                    if "music.youtube.com/youtubei/v1/" in url_str
                    else url_str
                )
                return orig_request(method, target_url, *args, **kwargs)
            raise primary_err

    session.request = resilient_request
    return session


# ---------------------------------------------------------------------------
# Direct InnerTube YouTube search & radio fallbacks (ytm-rs / youtubei.googleapis.com)
# ---------------------------------------------------------------------------

def _parse_duration_text(text):
    raw = str(text or "").strip()
    if not raw:
        return 0
    if re.fullmatch(r"\d+(?:\.\d+)?", raw):
        return int(float(raw))
    if re.fullmatch(r"\d{1,2}(?::\d{2}){1,2}", raw):
        total = 0
        for part in raw.split(":"):
            total = total * 60 + int(part)
        return total
    return 0


def _text_from_runs(obj):
    if isinstance(obj, str):
        return obj.strip()
    if not isinstance(obj, dict):
        return ""
    if "simpleText" in obj:
        return str(obj["simpleText"] or "").strip()
    runs = obj.get("runs")
    if isinstance(runs, list):
        return "".join(str(r.get("text") or "") for r in runs if isinstance(r, dict)).strip()
    return ""


def _parse_music_responsive_item(item):
    if not isinstance(item, dict):
        return None
    vid = ""
    playlist_data = item.get("playlistItemData")
    if isinstance(playlist_data, dict):
        vid = str(playlist_data.get("videoId") or "").strip()
    if not vid:
        overlay = ((item.get("overlay") or {}).get("musicItemThumbnailOverlayRenderer") or {})
        play_btn = (((overlay.get("content") or {}).get("musicPlayButtonRenderer") or {}).get("playNavigationEndpoint") or {})
        watch = play_btn.get("watchEndpoint") or {}
        vid = str(watch.get("videoId") or "").strip()
    if not vid:
        return None

    flex = item.get("flexColumns") or []
    title = ""
    artist = ""
    duration = 0
    if len(flex) >= 1:
        col0 = (flex[0] or {}).get("musicResponsiveListItemFlexColumnRenderer") or {}
        title = _text_from_runs(col0.get("text"))
    if len(flex) >= 2:
        col1 = (flex[1] or {}).get("musicResponsiveListItemFlexColumnRenderer") or {}
        runs = ((col1.get("text") or {}).get("runs") or [])
        artist_parts = []
        for r in runs:
            if not isinstance(r, dict):
                continue
            txt = str(r.get("text") or "").strip()
            if not txt or txt in ("•", "&", ",", "·", "Song", "Video"):
                continue
            dur = _parse_duration_text(txt)
            if dur > 0 and ":" in txt:
                duration = dur
                continue
            browse = ((r.get("navigationEndpoint") or {}).get("browseEndpoint") or {})
            bid = str(browse.get("browseId") or "")
            if bid.startswith("UC") or not artist_parts:
                if "views" not in txt.lower() and "plays" not in txt.lower():
                    artist_parts.append(txt)
        if artist_parts:
            artist = artist_parts[0]
    if not title:
        return None
    thumbs = ((((item.get("thumbnail") or {}).get("musicThumbnailRenderer") or {}).get("thumbnail") or {}).get("thumbnails") or [])
    thumb = str(thumbs[-1].get("url") or "") if thumbs and isinstance(thumbs[-1], dict) else f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    return {
        "id": vid,
        "title": title,
        "artist": artist or "Исполнитель неизвестен",
        "uploader": artist or "",
        "url": f"https://www.youtube.com/watch?v={vid}",
        "webpage_url": f"https://www.youtube.com/watch?v={vid}",
        "thumbnail": thumb,
        "duration": duration,
    }


def _parse_video_renderer(item):
    if not isinstance(item, dict):
        return None
    vid = str(item.get("videoId") or "").strip()
    if not vid:
        return None
    title = _text_from_runs(item.get("title"))
    if not title:
        return None
    artist = _text_from_runs(item.get("ownerText")) or _text_from_runs(item.get("longBylineText")) or _text_from_runs(item.get("shortBylineText"))
    duration = _parse_duration_text(_text_from_runs(item.get("lengthText")))
    thumbs = ((item.get("thumbnail") or {}).get("thumbnails") or [])
    thumb = str(thumbs[-1].get("url") or "") if thumbs and isinstance(thumbs[-1], dict) else f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    views_text = _text_from_runs(item.get("viewCountText"))
    views = None
    m_views = re.sub(r"[^\d]", "", views_text)
    if m_views.isdigit():
        views = int(m_views)
    return {
        "id": vid,
        "title": title,
        "artist": artist or "",
        "uploader": artist or "Исполнитель неизвестен",
        "url": f"https://www.youtube.com/watch?v={vid}",
        "webpage_url": f"https://www.youtube.com/watch?v={vid}",
        "thumbnail": thumb,
        "duration": duration,
        "view_count": views,
    }


def parse_innertube_search_results(payload, limit=25):
    """Extract track entry dicts from a YouTube/YouTube Music InnerTube search JSON response."""
    results = []
    seen = set()

    def walk(node):
        if len(results) >= limit:
            return
        if isinstance(node, dict):
            if "musicResponsiveListItemRenderer" in node:
                entry = _parse_music_responsive_item(node["musicResponsiveListItemRenderer"])
                if entry and entry["id"] not in seen:
                    seen.add(entry["id"])
                    results.append(entry)
                    return
            if "videoRenderer" in node:
                entry = _parse_video_renderer(node["videoRenderer"])
                if entry and entry["id"] not in seen:
                    seen.add(entry["id"])
                    results.append(entry)
                    return
            for val in node.values():
                walk(val)
        elif isinstance(node, list):
            for elem in node:
                walk(elem)

    walk(payload)
    return results[:limit]


def parse_innertube_next_tracks(payload, limit=50):
    """Extract track entries from `/youtubei/v1/next` (`playlistPanelVideoRenderer`)."""
    results = []
    seen = set()

    def walk(node):
        if len(results) >= limit:
            return
        if isinstance(node, dict):
            if "playlistPanelVideoRenderer" in node:
                r = node["playlistPanelVideoRenderer"]
                vid = str(r.get("videoId") or "").strip()
                title = _text_from_runs(r.get("title"))
                if vid and title and vid not in seen:
                    seen.add(vid)
                    artist = _text_from_runs(r.get("shortBylineText")) or _text_from_runs(r.get("longBylineText")) or "Исполнитель неизвестен"
                    duration = _parse_duration_text(_text_from_runs(r.get("lengthText")))
                    thumbs = ((r.get("thumbnail") or {}).get("thumbnails") or [])
                    thumb = str(thumbs[-1].get("url") or "") if thumbs and isinstance(thumbs[-1], dict) else f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                    results.append({
                        "source": "youtube",
                        "video_id": vid,
                        "url": f"https://music.youtube.com/watch?v={vid}",
                        "title": title,
                        "artist": artist,
                        "artist_metadata": [artist] if artist != "Исполнитель неизвестен" else [],
                        "thumbnail": thumb,
                        "duration": duration,
                    })
                    return
            for val in node.values():
                walk(val)
        elif isinstance(node, list):
            for elem in node:
                walk(elem)

    walk(payload)
    return results[:limit]


def innertube_search_youtube(query, limit=25, sort_mode="relevance", session=None):
    """Search YouTube/YouTube Music directly via `youtubei.googleapis.com`."""
    if requests is None or not str(query or "").strip():
        return []
    own_session = False
    if session is None:
        session = requests.Session()
        NetworkManager.instance().apply_to_requests_session(session)
        own_session = True
    try:
        # Try WEB_REMIX (songs) first, then WEB (general YouTube search)
        clients = [
            {
                "url": "https://youtubei.googleapis.com/youtubei/v1/search?prettyPrint=false",
                "headers": {
                    "User-Agent": WEB_UA,
                    "Content-Type": "application/json",
                    "X-YouTube-Client-Name": "67",
                    "X-YouTube-Client-Version": WEB_REMIX_CLIENT_VERSION,
                    "Origin": "https://music.youtube.com",
                },
                "payload": {
                    "context": {
                        "client": {
                            "clientName": "WEB_REMIX",
                            "clientVersion": WEB_REMIX_CLIENT_VERSION,
                            "hl": "en",
                            "gl": "US",
                        }
                    },
                    "query": query,
                    "params": "EgWKAQIIAWoMEAMQBBAJEAoQBRAV",
                },
            },
            {
                "url": "https://youtubei.googleapis.com/youtubei/v1/search?prettyPrint=false",
                "headers": {
                    "User-Agent": WEB_UA,
                    "Content-Type": "application/json",
                    "X-YouTube-Client-Name": "1",
                    "X-YouTube-Client-Version": WEB_CLIENT_VERSION,
                    "Origin": "https://www.youtube.com",
                },
                "payload": {
                    "context": {
                        "client": {
                            "clientName": "WEB",
                            "clientVersion": WEB_CLIENT_VERSION,
                            "hl": "en",
                            "gl": "US",
                        }
                    },
                    "query": query,
                    **({"params": "CAI%3D"} if sort_mode == "latest" else {}),
                },
            },
        ]
        entries = []
        for req_spec in clients:
            try:
                resp = session.post(req_spec["url"], json=req_spec["payload"], headers=req_spec["headers"], timeout=(4.0, 7.0))
                if resp.status_code == 200:
                    parsed = parse_innertube_search_results(resp.json(), limit=limit)
                    if parsed:
                        entries.extend(parsed)
                        if len(entries) >= limit:
                            break
            except Exception:
                continue
        return entries[:limit]
    finally:
        if own_session:
            try:
                session.close()
            except Exception:
                pass


def innertube_watch_radio(video_id, limit=50, session=None):
    """Fetch radio/mix playlist directly via `youtubei.googleapis.com/youtubei/v1/next`."""
    if requests is None or not str(video_id or "").strip():
        return []
    own_session = False
    if session is None:
        session = requests.Session()
        NetworkManager.instance().apply_to_requests_session(session)
        own_session = True
    try:
        resp = session.post(
            "https://youtubei.googleapis.com/youtubei/v1/next?prettyPrint=false",
            json={
                "context": {
                    "client": {
                        "clientName": "ANDROID_VR",
                        "clientVersion": "1.73.21",
                        "deviceMake": "Pico",
                        "deviceModel": "A8110",
                        "osName": "Android",
                        "osVersion": "10",
                        "androidSdkVersion": 29,
                        "hl": "en",
                        "gl": "US",
                    }
                },
                "videoId": video_id,
                "playlistId": f"RD{video_id}",
                "contentCheckOk": True,
                "racyCheckOk": True,
            },
            headers={
                "User-Agent": ANDROID_VR_UA,
                "Content-Type": "application/json",
                "X-YouTube-Client-Name": "28",
                "X-YouTube-Client-Version": "1.73.21",
            },
            timeout=(4.0, 7.0),
        )
        if resp.status_code == 200:
            return parse_innertube_next_tracks(resp.json(), limit=limit)
        return []
    except Exception:
        return []
