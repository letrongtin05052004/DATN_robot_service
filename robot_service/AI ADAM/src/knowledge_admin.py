"""CLI Quản trị Kho tri thức Internet có kiểm duyệt (Task H) cho ADAM."""

from __future__ import annotations

import argparse
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from src import config
from src.knowledge_store import KnowledgeStore
from src.safe_crawler import CrawlerSecurityError, SafeCrawler


def _print_error(msg: str) -> None:
    sys.stderr.write(f"[LỖI] {msg}\n")


def cmd_init(store: KnowledgeStore, args: argparse.Namespace) -> int:
    """Khởi tạo database, seed taxonomy và seed note mẫu so sánh."""
    seed_file = os.path.join(config.DATA_DIR, "seeds", "automation_vs_mechatronics.md")
    if os.path.exists(seed_file):
        try:
            with open(seed_file, "rb") as f:
                content = f.read()
            url_id = "seed://automation_vs_mechatronics"
            conn = store._get_connection()
            exists = conn.execute("SELECT id FROM web_documents WHERE url=?", (url_id,)).fetchone()
            conn.close()
            if not exists:
                doc_id, ver_id, action = store.ingest_document(
                    url_or_identifier=url_id,
                    content_bytes=content,
                    mime_type="text/markdown",
                    source_type="managed_note",
                    custom_title="So sánh Tự động hóa và Cơ điện tử: Hướng tiếp cận phù hợp theo mục tiêu",
                )
                print(f"[Init] Đã nạp seed note so sánh ở trạng thái PENDING_REVIEW: doc_id={doc_id}, ver_id={ver_id}")
            else:
                print(f"[Init] Seed note so sánh đã tồn tại (doc_id={exists[0]}).")
        except Exception as exc:
            _print_error(f"Lỗi khi nạp seed note: {exc}")
            return 1

    print("[Init] Khởi tạo cơ sở tri thức và taxonomy thành công.")
    return 0


def cmd_add_source(store: KnowledgeStore, args: argparse.Namespace) -> int:
    try:
        source_id = store.add_approved_source(
            hostname=args.hostname,
            scheme=args.scheme,
            path_prefix=args.path_prefix,
            trust_level=args.trust_level,
            allow_subdomains=args.allow_subdomains,
            recheck_interval_days=args.recheck_interval,
        )
        print(f"[Thành công] Đã thêm nguồn được phép: {args.hostname} (id={source_id})")
        return 0
    except Exception as exc:
        _print_error(str(exc))
        return 1


def cmd_list_sources(store: KnowledgeStore, args: argparse.Namespace) -> int:
    sources = store.list_approved_sources()
    if not sources:
        print("Chưa có nguồn allowlist nào được cấu hình.")
        return 0

    print(f"Tổng số nguồn được phép: {len(sources)}")
    print("-" * 75)
    for s in sources:
        sub = " (*.subdomain)" if s.get("allow_subdomains") else ""
        print(f"[{s['id']}] {s['scheme']}://{s['hostname']}{s['path_prefix']}{sub} | Trust: {s['trust_level']} | Recheck: {s['recheck_interval_days']}d")
    return 0


def cmd_list_topics(store: KnowledgeStore, args: argparse.Namespace) -> int:
    conn = store._get_connection()
    try:
        domains = conn.execute("SELECT * FROM knowledge_domains ORDER BY code").fetchall()
        for d in domains:
            print(f"\n[Miền] {d['name']} ({d['code']}): {d['description'] or ''}")
            topics = conn.execute(
                "SELECT * FROM knowledge_topics WHERE domain_code=? ORDER BY priority DESC, code",
                (d["code"],),
            ).fetchall()
            for t in topics:
                print(f"   - {t['name']} ({t['code']}) [Ưu tiên: {t['priority']}]: {t['description'] or ''}")
        return 0
    finally:
        conn.close()


def cmd_ingest_url(store: KnowledgeStore, args: argparse.Namespace) -> int:
    crawler = SafeCrawler(approved_sources=store.list_approved_sources())
    print(f"Bắt đầu thu thập an toàn: {args.url}")
    try:
        crawl_result = crawler.fetch(args.url)
    except CrawlerSecurityError as sec_err:
        _print_error(f"Từ chối an toàn thu thập URL: {sec_err}")
        return 1
    except Exception as exc:
        _print_error(f"Lỗi kết nối khi thu thập: {exc}")
        return 1

    if args.dry_run:
        print(f"[Dry-run] Tải thành công {crawl_result.byte_size} bytes. Content-hash: {crawl_result.content_hash}")
        return 0

    try:
        doc_id, ver_id, action = store.ingest_document(
            url_or_identifier=crawl_result.url,
            content_bytes=crawl_result.content_bytes,
            mime_type=crawl_result.mime_type,
            source_type="web",
        )
        print(f"[Thành công] Ingest tài liệu {action}: doc_id={doc_id}, ver_id={ver_id} (PENDING_REVIEW)")
        return 0
    except Exception as exc:
        _print_error(f"Lỗi khi lưu trữ tài liệu: {exc}")
        return 1


def cmd_ingest_file(store: KnowledgeStore, args: argparse.Namespace) -> int:
    if not os.path.exists(args.file):
        _print_error(f"File không tồn tại: {args.file}")
        return 1

    try:
        with open(args.file, "rb") as f:
            content = f.read()

        filename = os.path.basename(args.file)
        url_id = args.url or f"file://local/{filename}"

        # Xác định mime sơ bộ từ extension
        ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
        mime_map = {
            "html": "text/html", "htm": "text/html",
            "pdf": "application/pdf",
            "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "md": "text/markdown", "markdown": "text/markdown",
            "txt": "text/plain",
        }
        mime = mime_map.get(ext, "text/plain")

        doc_id, ver_id, action = store.ingest_document(
            url_or_identifier=url_id,
            content_bytes=content,
            mime_type=mime,
            source_type="file_upload",
            custom_title=args.title or "",
        )
        print(f"[Thành công] Ingest file {action}: doc_id={doc_id}, ver_id={ver_id} (PENDING_REVIEW)")
        return 0
    except Exception as exc:
        _print_error(f"Lỗi ingest file: {exc}")
        return 1


def cmd_ingest_note(store: KnowledgeStore, args: argparse.Namespace) -> int:
    if args.file:
        if not os.path.exists(args.file):
            _print_error(f"File không tồn tại: {args.file}")
            return 1
        with open(args.file, "rb") as f:
            content = f.read()
    elif args.text:
        content = args.text.encode("utf-8")
    else:
        _print_error("Cần cung cấp --text hoặc --file cho ghi chú.")
        return 1

    import uuid
    url_id = f"note://admin/{uuid.uuid4().hex[:8]}"
    title = args.title or "Ghi chú quản trị"

    try:
        doc_id, ver_id, action = store.ingest_document(
            url_or_identifier=url_id,
            content_bytes=content,
            mime_type="text/markdown",
            source_type="managed_note",
            custom_title=title,
        )
        print(f"[Thành công] Ingest ghi chú: doc_id={doc_id}, ver_id={ver_id} (PENDING_REVIEW)")
        return 0
    except Exception as exc:
        _print_error(f"Lỗi ingest note: {exc}")
        return 1


def cmd_list_pending(store: KnowledgeStore, args: argparse.Namespace) -> int:
    pending = store.list_pending()
    if not pending:
        print("Không có tài liệu nào đang chờ duyệt (PENDING_REVIEW).")
        return 0

    print(f"Tổng số phiên bản chờ duyệt: {len(pending)}")
    print("=" * 80)
    for p in pending:
        dup_warn = f" [CẢNH BÁO TRÙNG LẶP: doc_id={p['duplicate_of_id']}]" if p.get("duplicate_of_id") else ""
        print(f"Version ID: {p['version_id']} | Doc ID: {p['document_id']} | Loại: {p['source_type']}{dup_warn}")
        print(f"Tiêu đề: {p['title']}")
        print(f"URL/Nguồn: {p['url']}")
        print(f"Phân loại gợi ý: Miền '{p['classified_domain']}' - Chủ đề '{p['classified_topic']}' (độ tin cậy: {p['confidence']:.2f})")
        print(f"Tóm tắt trích xuất: {p['summary']}")
        print("-" * 80)
    return 0


def cmd_show(store: KnowledgeStore, args: argparse.Namespace) -> int:
    doc_id = args.document_id
    if not doc_id and args.version_id:
        conn = store._get_connection()
        row = conn.execute("SELECT document_id FROM source_versions WHERE id=?", (args.version_id,)).fetchone()
        conn.close()
        if row:
            doc_id = row["document_id"]

    if not doc_id:
        _print_error("Cần cung cấp --document-id hoặc --version-id.")
        return 1

    details = store.get_document_details(doc_id)
    if not details:
        _print_error(f"Không tìm thấy tài liệu với id={doc_id}")
        return 1

    print(f"Chi tiết tài liệu [{details['id']}]: {details['title']}")
    print(f"URL: {details['url']}")
    print(f"Trạng thái tổng: {details['review_status']}")
    print(f"Phiên bản đang duyệt: {details['current_approved_version_id']}")
    print(f"Phiên bản mới nhất: {details['latest_version_id']}")
    print(f"Hạn kiểm tra lại: {details['recheck_due_at']}")
    print("\nLịch sử các phiên bản:")
    for v in details["versions"]:
        print(f"  - Version {v['id']}: Hash={v['content_hash'][:12]}... | Status={v['review_status']} | Ngày: {v['fetched_at']}")
    print("\nLịch sử kiểm duyệt (Audit Trail):")
    for r in details["reviews"]:
        print(f"  - [{r['created_at']}] Chuyển {r['status_from']} -> {r['status_to']} bởi '{r['reviewer']}': {r['reason']}")
    return 0


def cmd_approve(store: KnowledgeStore, args: argparse.Namespace) -> int:
    ver_id = args.version_id
    if not ver_id and args.document_id:
        conn = store._get_connection()
        row = conn.execute("SELECT latest_version_id FROM web_documents WHERE id=?", (args.document_id,)).fetchone()
        conn.close()
        if row:
            ver_id = row["latest_version_id"]

    if not ver_id:
        _print_error("Cần cung cấp --version-id hoặc --document-id để phê duyệt.")
        return 1

    if not args.reviewer:
        _print_error("Bắt buộc phải có --reviewer.")
        return 1

    try:
        store.approve(ver_id, reviewer=args.reviewer, reason=args.reason or "")
        print(f"[Thành công] Đã phê duyệt phiên bản {ver_id} vào kho kiến thức hoạt động.")
        return 0
    except Exception as exc:
        _print_error(str(exc))
        return 1


def cmd_reject(store: KnowledgeStore, args: argparse.Namespace) -> int:
    ver_id = args.version_id
    if not ver_id and args.document_id:
        conn = store._get_connection()
        row = conn.execute("SELECT latest_version_id FROM web_documents WHERE id=?", (args.document_id,)).fetchone()
        conn.close()
        if row:
            ver_id = row["latest_version_id"]

    if not ver_id:
        _print_error("Cần cung cấp --version-id hoặc --document-id để từ chối.")
        return 1

    if not args.reviewer or not args.reason:
        _print_error("Từ chối bắt buộc phải có cả --reviewer và --reason.")
        return 1

    try:
        store.reject(ver_id, reviewer=args.reviewer, reason=args.reason)
        print(f"[Thành công] Đã từ chối phiên bản {ver_id}.")
        return 0
    except Exception as exc:
        _print_error(str(exc))
        return 1


def cmd_mark_expired(store: KnowledgeStore, args: argparse.Namespace) -> int:
    if not args.document_id:
        _print_error("Cần cung cấp --document-id.")
        return 1
    if not args.reviewer or not args.reason:
        _print_error("Đánh dấu hết hạn bắt buộc có --reviewer và --reason.")
        return 1

    try:
        store.mark_expired(args.document_id, reviewer=args.reviewer, reason=args.reason)
        print(f"[Thành công] Đã đánh dấu hết hạn tài liệu {args.document_id}.")
        return 0
    except Exception as exc:
        _print_error(str(exc))
        return 1


def cmd_mark_conflicted(store: KnowledgeStore, args: argparse.Namespace) -> int:
    if not args.document_id:
        _print_error("Cần cung cấp --document-id.")
        return 1
    if not args.reviewer or not args.reason:
        _print_error("Đánh dấu mâu thuẫn bắt buộc có --reviewer và --reason.")
        return 1

    try:
        store.mark_conflicted(args.document_id, reviewer=args.reviewer, reason=args.reason)
        print(f"[Thành công] Đã đánh dấu mâu thuẫn tài liệu {args.document_id}.")
        return 0
    except Exception as exc:
        _print_error(str(exc))
        return 1


def cmd_check_due(store: KnowledgeStore, args: argparse.Namespace) -> int:
    due_docs = store.check_due_documents()
    if not due_docs:
        print("Không có tài liệu nào tới hạn kiểm tra lại.")
        return 0

    print(f"Có {len(due_docs)} tài liệu tới hạn kiểm tra lại:")
    for d in due_docs:
        print(f"[{d['id']}] Hạn: {d['recheck_due_at']} | Status: {d['review_status']} | URL: {d['url']}")
    return 0


def cmd_refresh_due(store: KnowledgeStore, args: argparse.Namespace) -> int:
    due_docs = store.check_due_documents()
    if not due_docs:
        print("Không có tài liệu nào tới hạn cần làm mới.")
        return 0

    crawler = SafeCrawler(approved_sources=store.list_approved_sources())
    print(f"Đang kiểm tra lại {len(due_docs)} tài liệu đến hạn...")

    error_count = 0
    for d in due_docs:
        url = d["url"]
        if not (url.startswith("http://") or url.startswith("https://")):
            continue
        try:
            crawl_res = crawler.fetch(url)
            doc_id, ver_id, action = store.ingest_document(
                url_or_identifier=crawl_res.url,
                content_bytes=crawl_res.content_bytes,
                mime_type=crawl_res.mime_type,
            )
            print(f"  -> Tài liệu [{d['id']}] {url}: {action}")
        except Exception as exc:
            error_count += 1
            _print_error(f"Lỗi khi kiểm tra lại {url}: {exc}")

    if error_count > 0:
        _print_error(f"Kiểm tra lại hoàn tất với {error_count} lỗi.")
        return 1

    return 0


def cmd_reindex(store: KnowledgeStore, args: argparse.Namespace) -> int:
    print("Bắt đầu tái chỉ mục (Reindex FTS5 và Vector DB)...")
    try:
        store.reindex()
        print("[Thành công] Tái chỉ mục hoàn tất.")
        return 0
    except Exception as exc:
        _print_error(f"Tái chỉ mục thất bại: {exc}")
        return 1


def main(argv: list[str] | None = None) -> int:
    common_parser = argparse.ArgumentParser(add_help=False)
    common_parser.add_argument("--db-path", help="Đường dẫn file SQLite database")

    parser = argparse.ArgumentParser(
        description="Công cụ quản trị Kho tri thức ADAM (Task H)",
        parents=[common_parser],
    )
    subparsers = parser.add_subparsers(dest="command", help="Lệnh quản trị")

    def add_cmd(name: str, **kwargs):
        return subparsers.add_parser(name, parents=[common_parser], **kwargs)

    # init
    add_cmd("init", help="Khởi tạo database và seed taxonomy")

    # add-source
    p_add_src = add_cmd("add-source", help="Thêm nguồn vào allowlist")
    p_add_src.add_argument("--hostname", required=True, help="Tên miền (ví dụ: iuh.edu.vn)")
    p_add_src.add_argument("--scheme", default="https", help="Giao thức (mặc định https)")
    p_add_src.add_argument("--path-prefix", default="/", help="Tiền tố đường dẫn cho phép")
    p_add_src.add_argument("--trust-level", default="TRUSTED", help="Mức tin cậy")
    p_add_src.add_argument("--allow-subdomains", action="store_true", help="Cho phép subdomain")
    p_add_src.add_argument("--recheck-interval", type=int, default=30, help="Số ngày kiểm tra lại")

    # list-sources
    add_cmd("list-sources", help="Liệt kê nguồn allowlist")

    # list-topics
    add_cmd("list-topics", help="Liệt kê taxonomy miền và chủ đề")

    # ingest-url
    p_ing_url = add_cmd("ingest-url", help="Thu thập và nạp từ URL allowlist")
    p_ing_url.add_argument("--url", required=True, help="URL cần thu thập")
    p_ing_url.add_argument("--dry-run", action="store_true", help="Chỉ kiểm tra tải mà không lưu")

    # ingest-file
    p_ing_file = add_cmd("ingest-file", help="Nạp tài liệu từ file cục bộ")
    p_ing_file.add_argument("--file", required=True, help="Đường dẫn file")
    p_ing_file.add_argument("--url", help="URL định danh tùy chọn")
    p_ing_file.add_argument("--title", help="Tiêu đề tùy chọn")

    # ingest-note
    p_ing_note = add_cmd("ingest-note", help="Nạp ghi chú quản trị")
    p_ing_note.add_argument("--title", help="Tiêu đề ghi chú")
    p_ing_note.add_argument("--text", help="Nội dung ghi chú")
    p_ing_note.add_argument("--file", help="Đọc ghi chú từ file")

    # list-pending
    add_cmd("list-pending", help="Liệt kê các phiên bản chờ duyệt")

    # show
    p_show = add_cmd("show", help="Xem chi tiết tài liệu và lịch sử")
    p_show.add_argument("--document-id", type=int, help="ID tài liệu")
    p_show.add_argument("--version-id", type=int, help="ID phiên bản")

    # approve
    p_app = add_cmd("approve", help="Phê duyệt phiên bản")
    p_app.add_argument("--version-id", type=int, help="ID phiên bản")
    p_app.add_argument("--document-id", type=int, help="ID tài liệu (sẽ lấy latest version)")
    p_app.add_argument("--reviewer", required=True, help="Tên / Mã người duyệt")
    p_app.add_argument("--reason", default="", help="Lý do duyệt")

    # reject
    p_rej = add_cmd("reject", help="Từ chối phiên bản")
    p_rej.add_argument("--version-id", type=int, help="ID phiên bản")
    p_rej.add_argument("--document-id", type=int, help="ID tài liệu")
    p_rej.add_argument("--reviewer", required=True, help="Tên người duyệt")
    p_rej.add_argument("--reason", required=True, help="Lý do từ chối")

    # mark-expired
    p_exp = add_cmd("mark-expired", help="Đánh dấu tài liệu hết hạn")
    p_exp.add_argument("--document-id", type=int, required=True, help="ID tài liệu")
    p_exp.add_argument("--reviewer", required=True, help="Tên người thực hiện")
    p_exp.add_argument("--reason", required=True, help="Lý do hết hạn")

    # mark-conflicted
    p_conf = add_cmd("mark-conflicted", help="Đánh dấu tài liệu có mâu thuẫn")
    p_conf.add_argument("--document-id", type=int, required=True, help="ID tài liệu")
    p_conf.add_argument("--reviewer", required=True, help="Tên người thực hiện")
    p_conf.add_argument("--reason", required=True, help="Lý do mâu thuẫn")

    # check-due
    add_cmd("check-due", help="Kiểm tra tài liệu tới hạn")

    # refresh-due
    p_ref = add_cmd("refresh-due", help="Kiểm tra lại tài liệu tới hạn")
    p_ref.add_argument("--once", action="store_true", help="Chạy một lần")

    # reindex
    add_cmd("reindex", help="Tái đồng bộ FTS5 và Chroma")

    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0

    cli_db_path = getattr(args, "db_path", None) or os.getenv("SQLITE_DB_PATH") or config.SQLITE_DB_PATH
    store = KnowledgeStore(db_path=cli_db_path)
    commands = {
        "init": cmd_init,
        "add-source": cmd_add_source,
        "list-sources": cmd_list_sources,
        "list-topics": cmd_list_topics,
        "ingest-url": cmd_ingest_url,
        "ingest-file": cmd_ingest_file,
        "ingest-note": cmd_ingest_note,
        "list-pending": cmd_list_pending,
        "show": cmd_show,
        "approve": cmd_approve,
        "reject": cmd_reject,
        "mark-expired": cmd_mark_expired,
        "mark-conflicted": cmd_mark_conflicted,
        "check-due": cmd_check_due,
        "refresh-due": cmd_refresh_due,
        "reindex": cmd_reindex,
    }

    handler = commands.get(args.command)
    if not handler:
        _print_error(f"Lệnh không xác định: {args.command}")
        return 1

    return handler(store, args)


if __name__ == "__main__":
    sys.exit(main())
