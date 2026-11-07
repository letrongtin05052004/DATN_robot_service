"""Bộ thu thập dữ liệu web an toàn (SafeCrawler) cho ADAM.

Áp dụng các biện pháp phòng chống SSRF, DNS rebinding, chuyển hướng trái phép,
giới hạn dung lượng và kiểm tra MIME type theo allowlist nghiêm ngặt.
"""

from __future__ import annotations

import hashlib
import ipaddress
import posixpath
import re
import socket
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from src import config


class CrawlerSecurityError(Exception):
    """Lỗi vi phạm an toàn khi thu thập dữ liệu web."""
    pass


@dataclass
class CrawlResult:
    url: str
    status_code: int
    headers: dict[str, str]
    content_bytes: bytes
    mime_type: str
    content_hash: str
    byte_size: int
    fetched_at: str


LOGIN_PATH_PATTERNS = (
    r"/login\b",
    r"/signin\b",
    r"/sign-in\b",
    r"/auth\b",
    r"/wp-login\b",
    r"/oauth\b",
    r"/sso\b",
    r"/account/login\b",
    r"/user/login\b",
)

DISALLOWED_EXTENSIONS = frozenset({
    ".exe", ".dll", ".so", ".bin", ".elf", ".msi", ".bat", ".cmd", ".sh",
    ".ps1", ".vbs", ".js", ".jar", ".zip", ".tar", ".gz", ".tgz", ".7z",
    ".rar", ".iso", ".dmg", ".apk", ".com", ".scr", ".pif", ".cpl", ".app",
})


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def is_ip_disallowed(ip_str: str) -> bool:
    """Kiểm tra IP có thuộc dải cấm (loopback, private, link-local, multicast, v.v.)."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True

    return (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def default_dns_resolver(hostname: str) -> list[str]:
    """Phân giải tên miền ra danh sách IP (A và AAAA)."""
    try:
        addrinfo = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        ips = [info[4][0] for info in addrinfo]
        return list(dict.fromkeys(ips))
    except Exception as exc:
        raise CrawlerSecurityError(f"Không thể phân giải DNS cho hostname '{hostname}': {exc}")


def normalize_url(raw_url: str) -> str:
    """Chuẩn hóa URL, kiểm tra scheme và chặn URL có chứa userinfo/credentials."""
    parsed = urllib.parse.urlsplit(raw_url.strip())

    if parsed.scheme.lower() not in ("http", "https"):
        raise CrawlerSecurityError(f"Scheme '{parsed.scheme}' không được hỗ trợ; chỉ chấp nhận http/https.")

    if parsed.username or parsed.password:
        raise CrawlerSecurityError("URL chứa thông tin xác thực (userinfo / credentials) bị từ chối.")

    # Chuẩn hóa IDNA hostname
    hostname = parsed.hostname
    if not hostname:
        raise CrawlerSecurityError("URL thiếu hostname hợp lệ.")

    try:
        idna_host = hostname.encode("idna").decode("ascii").lower()
    except Exception as exc:
        raise CrawlerSecurityError(f"Hostname IDNA không hợp lệ: {exc}")

    # Bỏ cổng mặc định
    port = parsed.port
    netloc = idna_host
    if port and not ((parsed.scheme == "http" and port == 80) or (parsed.scheme == "https" and port == 443)):
        netloc = f"{idna_host}:{port}"

    # Chuẩn hóa path
    path = parsed.path or "/"
    # Bỏ fragment, giữ query
    return urllib.parse.urlunsplit((parsed.scheme.lower(), netloc, path, parsed.query, ""))


class SafeCrawler:
    """Crawler an toàn với injectable DNS resolver và HTTP transport để kiểm thử."""

    def __init__(
        self,
        approved_sources: list[dict[str, Any]] | None = None,
        dns_resolver: Callable[[str], list[str]] | None = None,
        transport: Any = None,
        max_hops: int | None = None,
        max_bytes: int | None = None,
        timeout: float | None = None,
        allowed_mime_types: tuple[str, ...] | None = None,
        require_https: bool = True,
    ):
        self.approved_sources = approved_sources or []
        self.dns_resolver = dns_resolver or default_dns_resolver
        self.transport = transport
        self.max_hops = max_hops if max_hops is not None else config.CRAWLER_MAX_HOPS
        self.max_bytes = max_bytes if max_bytes is not None else config.CRAWLER_MAX_BYTES
        self.timeout = timeout if timeout is not None else config.CRAWLER_TIMEOUT_SECONDS
        self.allowed_mime_types = allowed_mime_types or config.ALLOWED_MIME_TYPES
        self.require_https = require_https

    def set_approved_sources(self, sources: list[dict[str, Any]]) -> None:
        self.approved_sources = sources

    def _match_approved_source(self, url: str) -> dict[str, Any]:
        parsed = urllib.parse.urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        scheme = parsed.scheme.lower()
        path = parsed.path or "/"

        for src in self.approved_sources:
            if not src.get("is_active", 1):
                continue

            src_host = src["hostname"].lower().strip()
            allow_sub = bool(src.get("allow_subdomains", 0))

            host_matched = False
            if hostname == src_host:
                host_matched = True
            elif allow_sub and hostname.endswith("." + src_host):
                host_matched = True

            if not host_matched:
                continue

            # Kiểm tra scheme policy
            src_scheme = src.get("scheme", "https").lower().strip()
            if src_scheme and scheme != src_scheme:
                continue

            # Kiểm tra path policy
            src_path = (src.get("path_prefix") or "/").strip()
            if not src_path:
                src_path = "/"
            if src_path != "/":
                clean_prefix = src_path.rstrip("/")
                if path != clean_prefix and not path.startswith(clean_prefix + "/"):
                    continue
            else:
                if not path.startswith("/"):
                    continue

            return src

        raise CrawlerSecurityError(f"Hostname '{hostname}' hoặc đường dẫn '{path}' không nằm trong nguồn được phép (approved_sources).")

    def _validate_target_url(self, url: str) -> tuple[str, dict[str, Any]]:
        norm_url = normalize_url(url)
        parsed = urllib.parse.urlsplit(norm_url)

        if self.require_https and parsed.scheme != "https":
            raise CrawlerSecurityError(f"Yêu cầu HTTPS cho nguồn truy cập: '{norm_url}'.")

        # Kiểm tra phần mở rộng tệp bị cấm (executable, archive, binary, script)
        _, ext = posixpath.splitext(parsed.path.lower())
        if ext in DISALLOWED_EXTENSIONS:
            raise CrawlerSecurityError(f"Phần mở rộng tệp '{ext}' bị từ chối; chỉ hỗ trợ HTML, PDF, PPTX, TXT, MD.")

        # Kiểm tra đường dẫn đăng nhập/xác thực
        path = parsed.path.lower()
        for pattern in LOGIN_PATH_PATTERNS:
            if re.search(pattern, path):
                raise CrawlerSecurityError(f"Phát hiện đường dẫn đăng nhập/xác thực cấm: '{path}'.")

        # Khớp với allowlist
        matched_source = self._match_approved_source(norm_url)

        # Phân giải DNS và kiểm tra IP chống SSRF
        hostname = parsed.hostname or ""
        ips = self.dns_resolver(hostname)
        if not ips:
            raise CrawlerSecurityError(f"Không tìm thấy địa chỉ IP nào cho '{hostname}'.")

        for ip in ips:
            if is_ip_disallowed(ip):
                raise CrawlerSecurityError(f"IP '{ip}' của host '{hostname}' thuộc dải IP cấm/nội bộ (SSRF prevention).")

        return norm_url, matched_source

    def _default_get(self, url: str, stream: bool, timeout: float):
        import requests
        headers = {
            "User-Agent": config.CRAWLER_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/pdf,application/vnd.openxmlformats-officedocument.presentationml.presentation,text/plain;q=0.9,*/*;q=0.8",
        }
        return requests.get(url, headers=headers, stream=stream, timeout=timeout, allow_redirects=False)

    def fetch(self, raw_url: str) -> CrawlResult:
        """Tải tài liệu với xác thực hop-by-hop và stream byte giới hạn."""
        current_url = raw_url
        hops = 0

        while True:
            current_url, matched_source = self._validate_target_url(current_url)

            # Gọi HTTP GET
            if self.transport is not None:
                if hasattr(self.transport, "get"):
                    resp = self.transport.get(current_url, stream=True, timeout=self.timeout, allow_redirects=False)
                elif callable(self.transport):
                    resp = self.transport(current_url, stream=True, timeout=self.timeout, allow_redirects=False)
                else:
                    raise RuntimeError("Invalid transport dependency provided.")
            else:
                resp = self._default_get(current_url, stream=True, timeout=self.timeout)

            status_code = getattr(resp, "status_code", 200)
            headers = dict(getattr(resp, "headers", {}))
            # Chuẩn hóa header keys về chữ thường
            headers_lower = {k.lower(): v for k, v in headers.items()}

            # Xử lý Redirect (301, 302, 303, 307, 308)
            if status_code in (301, 302, 303, 307, 308):
                location = headers_lower.get("location")
                if not location:
                    raise CrawlerSecurityError(f"Nhận mã chuyển hướng {status_code} nhưng không có header Location.")

                hops += 1
                if hops > self.max_hops:
                    raise CrawlerSecurityError(f"Vượt quá số lần chuyển hướng tối đa ({self.max_hops}).")

                # Tính URL chuyển hướng tuyệt đối
                redirect_url = urllib.parse.urljoin(current_url, location)
                current_url = redirect_url
                continue

            if status_code != 200:
                raise CrawlerSecurityError(f"Yêu cầu thất bại với mã trạng thái HTTP {status_code}.")

            # Kiểm tra Content-Length khai báo
            content_length_header = headers_lower.get("content-length")
            if content_length_header:
                try:
                    declared_len = int(content_length_header)
                    if declared_len > self.max_bytes:
                        raise CrawlerSecurityError(f"Dung lượng khai báo {declared_len} bytes vượt quá giới hạn {self.max_bytes} bytes.")
                except ValueError:
                    pass

            # Kiểm tra MIME type
            raw_content_type = headers_lower.get("content-type", "application/octet-stream")
            mime_type = raw_content_type.split(";")[0].strip().lower()
            if mime_type not in self.allowed_mime_types:
                raise CrawlerSecurityError(f"MIME type '{mime_type}' không nằm trong danh sách cho phép.")

            # Đọc nội dung dạng stream để kiểm soát dung lượng thực tế
            content_chunks: list[bytes] = []
            total_bytes = 0

            # Hỗ trợ cả requests stream (iter_content) và đối tượng có read/content
            if hasattr(resp, "iter_content"):
                for chunk in resp.iter_content(chunk_size=8192):
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > self.max_bytes:
                        raise CrawlerSecurityError(f"Dung lượng tải thực tế vượt quá giới hạn {self.max_bytes} bytes.")
                    content_chunks.append(chunk)
            elif hasattr(resp, "content"):
                chunk = resp.content
                total_bytes = len(chunk)
                if total_bytes > self.max_bytes:
                    raise CrawlerSecurityError(f"Dung lượng tải thực tế vượt quá giới hạn {self.max_bytes} bytes.")
                content_chunks.append(chunk)
            elif hasattr(resp, "read"):
                while True:
                    chunk = resp.read(8192)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > self.max_bytes:
                        raise CrawlerSecurityError(f"Dung lượng tải thực tế vượt quá giới hạn {self.max_bytes} bytes.")
                    content_chunks.append(chunk)

            full_bytes = b"".join(content_chunks)

            # Kiểm tra chữ ký executable / binary nguy hiểm (MZ, ELF)
            if full_bytes.startswith(b"MZ"):
                raise CrawlerSecurityError("Nội dung bắt đầu bằng chữ ký PE/DOS executable (MZ); từ chối thu thập.")
            if full_bytes.startswith(b"\x7fELF"):
                raise CrawlerSecurityError("Nội dung bắt đầu bằng chữ ký ELF executable; từ chối thu thập.")

            # Kiểm tra tính toàn vẹn chữ ký theo MIME type khai báo
            if mime_type == "application/pdf":
                if not (b"%PDF-" in full_bytes[:1024]):
                    raise CrawlerSecurityError("Tệp khai báo MIME PDF nhưng thiếu chữ ký %PDF- hợp lệ.")
            elif mime_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation":
                if not full_bytes.startswith(b"PK\x03\x04"):
                    raise CrawlerSecurityError("Tệp khai báo MIME PPTX nhưng thiếu chữ ký ZIP/OpenXML hợp lệ.")
            elif mime_type in ("text/plain", "text/markdown", "text/html"):
                if full_bytes.startswith(b"PK\x03\x04") or full_bytes.startswith(b"PK\x05\x06"):
                    raise CrawlerSecurityError("Nội dung có chữ ký ZIP/archive nhưng khai báo MIME văn bản (MIME spoofing).")
                if b"\x00" in full_bytes[:1024]:
                    raise CrawlerSecurityError("Nội dung chứa null byte nhị phân nhưng khai báo MIME văn bản (MIME spoofing).")

            # Phát hiện biểu mẫu đăng nhập trong HTML
            if mime_type == "text/html":
                lower_html = full_bytes[:4096].lower()
                if b'type="password"' in lower_html or b"type='password'" in lower_html:
                    raise CrawlerSecurityError("Trang chứa biểu mẫu đăng nhập mật khẩu; từ chối thu thập.")

            content_hash = hashlib.sha256(full_bytes).hexdigest()

            return CrawlResult(
                url=current_url,
                status_code=status_code,
                headers=headers,
                content_bytes=full_bytes,
                mime_type=mime_type,
                content_hash=content_hash,
                byte_size=total_bytes,
                fetched_at=_utc_now_iso(),
            )
