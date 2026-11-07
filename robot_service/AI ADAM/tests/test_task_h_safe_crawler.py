"""Unit tests cho SafeCrawler và Document Extractors với mock DNS & Transport (Task H)."""

import io
import os
import sys
import unittest
from unittest.mock import MagicMock

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from src.document_extractors import extract_document, extract_html, extract_text_or_markdown
from src.safe_crawler import CrawlerSecurityError, SafeCrawler, normalize_url


class MockResponse:
    def __init__(self, status_code=200, headers=None, content=b""):
        self.status_code = status_code
        self.headers = headers or {"content-type": "text/html; charset=utf-8"}
        self.content = content

    def iter_content(self, chunk_size=8192):
        for i in range(0, len(self.content), chunk_size):
            yield self.content[i:i + chunk_size]


class SafeCrawlerSecurityTests(unittest.TestCase):
    def setUp(self):
        self.approved_sources = [
            {
                "hostname": "iuh.edu.vn",
                "scheme": "https",
                "path_prefix": "/",
                "allow_subdomains": 1,
                "is_active": 1,
            },
            {
                "hostname": "tailieu.vn",
                "scheme": "https",
                "path_prefix": "/ky-thuat",
                "allow_subdomains": 0,
                "is_active": 1,
            },
        ]
        # Mock DNS mặc định trả về IP công cộng hợp lệ
        self.mock_dns = lambda host: ["93.184.216.34"]

    def test_normalize_url_rejects_credentials_and_invalid_schemes(self):
        with self.assertRaises(CrawlerSecurityError):
            normalize_url("https://user:password@iuh.edu.vn/page")

        with self.assertRaises(CrawlerSecurityError):
            normalize_url("ftp://iuh.edu.vn/document.pdf")

        with self.assertRaises(CrawlerSecurityError):
            normalize_url("file:///C:/secret.txt")

    def test_allowlist_enforcement(self):
        crawler = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=self.mock_dns,
            transport=lambda url, **kw: MockResponse(200, {"content-type": "text/html"}, b"<html>OK</html>"),
        )

        # 1. Host nằm trong allowlist
        res = crawler.fetch("https://iuh.edu.vn/co-khi")
        self.assertEqual(res.status_code, 200)

        # 2. Subdomain hợp lệ khi cờ allow_subdomains=1
        res_sub = crawler.fetch("https://fme.iuh.edu.vn/tin-tuc")
        self.assertEqual(res_sub.status_code, 200)

        # 3. Host ngoài allowlist bị chặn
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://google.com")

        # 4. Sai path_prefix bị chặn
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://tailieu.vn/kinh-te")

    def test_ssrf_blocks_private_and_loopback_ips(self):
        bad_ips = [
            "127.0.0.1",
            "127.0.0.5",
            "::1",
            "10.0.0.1",
            "192.168.1.100",
            "172.16.0.50",
            "169.254.169.254",  # AWS/cloud metadata IP
            "224.0.0.1",        # Multicast
            "0.0.0.0",          # Unspecified
        ]
        for ip in bad_ips:
            with self.subTest(ip=ip):
                crawler = SafeCrawler(
                    approved_sources=self.approved_sources,
                    dns_resolver=lambda host, target_ip=ip: [target_ip],
                    transport=lambda url, **kw: MockResponse(),
                )
                with self.assertRaises(CrawlerSecurityError):
                    crawler.fetch("https://iuh.edu.vn/internal")

    def test_blocks_login_and_auth_paths(self):
        crawler = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=self.mock_dns,
            transport=lambda url, **kw: MockResponse(),
        )
        login_urls = [
            "https://iuh.edu.vn/login",
            "https://iuh.edu.vn/auth/callback",
            "https://iuh.edu.vn/wp-login.php",
            "https://iuh.edu.vn/account/login",
        ]
        for url in login_urls:
            with self.subTest(url=url):
                with self.assertRaises(CrawlerSecurityError):
                    crawler.fetch(url)

    def test_redirect_to_disallowed_host_or_private_ip_is_blocked(self):
        # Giả lập redirect từ host hợp lệ sang host cấm
        responses = {
            "https://iuh.edu.vn/old-page": MockResponse(
                status_code=301,
                headers={"location": "https://malicious-site.com/steal", "content-type": "text/html"},
            ),
        }
        crawler = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=self.mock_dns,
            transport=lambda url, **kw: responses.get(url, MockResponse(404)),
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/old-page")

        # Giả lập redirect sang IP nội bộ (SSRF qua redirect)
        responses_ssrf = {
            "https://iuh.edu.vn/hop1": MockResponse(
                status_code=302,
                headers={"location": "https://iuh.edu.vn/hop2", "content-type": "text/html"},
            ),
            "https://iuh.edu.vn/hop2": MockResponse(status_code=200, content=b"secret"),
        }
        # Hop 2 trả về IP 127.0.0.1
        crawler_ssrf = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=lambda host: ["127.0.0.1"],
            transport=lambda url, **kw: responses_ssrf.get(url, MockResponse()),
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler_ssrf.fetch("https://iuh.edu.vn/hop1")

    def test_redirect_exceeding_max_hops_is_aborted(self):
        # Vòng lặp chuyển hướng vô tận
        crawler = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=self.mock_dns,
            transport=lambda url, **kw: MockResponse(
                status_code=302,
                headers={"location": url + "-next", "content-type": "text/html"},
            ),
            max_hops=3,
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/loop")

    def test_oversized_response_declared_and_streamed(self):
        # 1. Khai báo Content-Length vượt quá giới hạn
        crawler = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=self.mock_dns,
            transport=lambda url, **kw: MockResponse(
                200,
                headers={"content-type": "text/html", "content-length": "20000000"},
                content=b"test",
            ),
            max_bytes=1000,
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/big-file")

        # 2. Không khai báo Content-Length nhưng dữ liệu thực tế vượt ngưỡng
        crawler_stream = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=self.mock_dns,
            transport=lambda url, **kw: MockResponse(
                200,
                headers={"content-type": "text/html"},
                content=b"A" * 2500,
            ),
            max_bytes=1000,
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler_stream.fetch("https://iuh.edu.vn/stream-oversize")

    def test_disallowed_mime_type_is_blocked(self):
        crawler = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=self.mock_dns,
            transport=lambda url, **kw: MockResponse(
                200,
                headers={"content-type": "application/x-msdownload"},
                content=b"exe data",
            ),
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/setup.exe")

    def test_path_prefix_does_not_match_sibling_paths(self):
        sources = [
            {
                "hostname": "example.com",
                "scheme": "https",
                "path_prefix": "/docs",
                "allow_subdomains": 0,
                "is_active": 1,
            },
        ]
        crawler = SafeCrawler(
            approved_sources=sources,
            dns_resolver=self.mock_dns,
            transport=lambda url, **kw: MockResponse(200, {"content-type": "text/html"}, b"<html>Doc OK</html>"),
        )
        # 1. Đường dẫn chính xác prefix hoặc thư mục con hợp lệ
        res_exact = crawler.fetch("https://example.com/docs")
        self.assertEqual(res_exact.status_code, 200)

        res_slash = crawler.fetch("https://example.com/docs/")
        self.assertEqual(res_slash.status_code, 200)

        res_sub = crawler.fetch("https://example.com/docs/manual.html")
        self.assertEqual(res_sub.status_code, 200)

        # 2. Tiền tố tương tự nhưng là đường dẫn khác phải bị chặn
        bad_paths = [
            "https://example.com/docs-evil",
            "https://example.com/docs_secret",
            "https://example.com/documentation",
        ]
        for url in bad_paths:
            with self.subTest(url=url):
                with self.assertRaises(CrawlerSecurityError):
                    crawler.fetch(url)

    def test_disallowed_file_extensions_blocked(self):
        crawler = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=self.mock_dns,
            transport=lambda url, **kw: MockResponse(200, {"content-type": "text/plain"}, b"dummy content"),
        )
        disallowed_urls = [
            "https://iuh.edu.vn/payload.exe",
            "https://iuh.edu.vn/archive.zip",
            "https://iuh.edu.vn/library.dll",
            "https://iuh.edu.vn/installer.msi",
            "https://iuh.edu.vn/script.bat",
            "https://iuh.edu.vn/deploy.sh",
        ]
        for url in disallowed_urls:
            with self.subTest(url=url):
                with self.assertRaises(CrawlerSecurityError):
                    crawler.fetch(url)

    def test_mime_spoofing_pe_mz_and_binary_signatures_blocked(self):
        crawler = SafeCrawler(
            approved_sources=self.approved_sources,
            dns_resolver=self.mock_dns,
        )

        # 1. PE MZ executable đóng giả text/plain
        crawler.transport = lambda url, **kw: MockResponse(
            200,
            headers={"content-type": "text/plain"},
            content=b"MZ\x90\x00\x03\x00\x00\x00fake pe header",
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/fake-text")

        # 2. ELF binary đóng giả text/html
        crawler.transport = lambda url, **kw: MockResponse(
            200,
            headers={"content-type": "text/html"},
            content=b"\x7fELF\x02\x01\x01\x00fake elf",
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/fake-html")

        # 3. ZIP archive đóng giả text/plain
        crawler.transport = lambda url, **kw: MockResponse(
            200,
            headers={"content-type": "text/plain"},
            content=b"PK\x03\x04fake zip content",
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/fake-zip-as-text")

        # 4. Null byte trong nội dung văn bản
        crawler.transport = lambda url, **kw: MockResponse(
            200,
            headers={"content-type": "text/plain"},
            content=b"Normal text with \x00 null bytes inside",
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/null-text")

        # 5. File PDF khai báo nhưng thiếu chữ ký %PDF-
        crawler.transport = lambda url, **kw: MockResponse(
            200,
            headers={"content-type": "application/pdf"},
            content=b"NOT_A_PDF_FILE",
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/document.pdf")

        # 6. File PPTX khai báo nhưng thiếu chữ ký ZIP PK\x03\x04
        crawler.transport = lambda url, **kw: MockResponse(
            200,
            headers={"content-type": "application/vnd.openxmlformats-officedocument.presentationml.presentation"},
            content=b"NOT_A_PPTX_FILE",
        )
        with self.assertRaises(CrawlerSecurityError):
            crawler.fetch("https://iuh.edu.vn/slides.pptx")


class DocumentExtractorsTests(unittest.TestCase):
    def test_extract_html_strips_scripts_and_extracts_metadata(self):
        html_content = b"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Gia cong phay CNC - Bo mon Che tao may</title>
            <meta name="author" content="TS. Tran Van B">
            <meta property="article:published_time" content="2026-05-10T08:00:00Z">
            <style>body { color: red; }</style>
            <script>alert("ignore me");</script>
        </head>
        <body>
            <nav><a href="/">Trang chu</a></nav>
            <main>
                <h1>Nguyen ly phay CNC hien dai</h1>
                <p>May phay CNC giup gia cong cac be mat phuc tap voi do chinh xac cao.</p>
                <p>Cac dao phay ngon carbide duoc dung pho bien cho vat lieu kim loai.</p>
            </main>
            <footer>Lien he khoa: 028-123456</footer>
        </body>
        </html>
        """
        doc = extract_html(html_content)
        self.assertEqual(doc.title, "Gia cong phay CNC - Bo mon Che tao may")
        self.assertEqual(doc.author, "TS. Tran Van B")
        self.assertEqual(doc.published_at, "2026-05-10T08:00:00Z")
        self.assertIn("May phay CNC", doc.text)
        self.assertNotIn("alert", doc.text)
        self.assertNotIn("Trang chu", doc.text)
        self.assertNotIn("Lien he khoa", doc.text)

    def test_extract_text_and_markdown(self):
        md = b"# He thong SCADA cong nghiep\n\nSCADA thu thap du lieu thoi gian thuc tu cac PLC."
        doc = extract_text_or_markdown(md, mime_type="text/markdown")
        self.assertEqual(doc.title, "He thong SCADA cong nghiep")
        self.assertIn("thu thap du lieu", doc.text)

    def test_extract_document_dispatcher(self):
        txt_content = b"Dong co buoc duoc dieu khien boi cac xung vuong."
        doc = extract_document(txt_content, mime_type="text/plain", filename="stepper.txt")
        self.assertIn("Dong co buoc", doc.text)
        self.assertEqual(doc.title, "stepper")


if __name__ == "__main__":
    unittest.main()
