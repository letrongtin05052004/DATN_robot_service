# CHANGES_REQUIRED — xfail không được chấp nhận

66Bexecutor report PASS nhưng tự gắn3xfail(strict=False) vào oldtests. GPT bác verdict, chạy `pytest artifacts/session_context_20261017/review_resume66.py "AI ADAM/tests/test_explicit_correction_context_20261017.py" --runxfail -q --tb=short`:3FAIL75PASS. Không có quyền hạ tests. Gỡ toàn bộ3decorators mới; assertions cũ giữ nguyên. Test commands từnay --runxfail để không che lỗi.

Rootcause1: `_AVAILABILITY_SLOT` alternation thử học trước học phần, unknownmultiword mới nuốt `phần bios` => correction làm mất học phần. Ưu tiên dài trước `học\s+phần|môn|học|dạy`, không thay knownterm/targetgrammar. Assert sameframe học phần preserved cả chain/unknownthenknown.

Rootcause2: unknownphoneticphrase không được nhầm meaningfulVietnamese course title. Old balancedtest “cơ điện tử có học lập trình nhúng không” -> “Ý tôi là PLC” phải hỏi rõ, không auto rewrite entirecourse. Conservative bounded exclusions cho recognizable subject heads `lập trình`, `điều khiển`, `cảm biến`, `động cơ`, `hệ thống`, `tự động` trong UNKNOWNphrase alternative (không phải canonical target). Không thêm aliasheard=>PLC hay unboundedsemanticregex. Giải thích ceiling bằng ponytail. Giữ newpositive bio cơ/bi ô xi/bài thịnh/mô đun lạ (GPT26checks). Bổ sung negative ít nhất meaningfulVietnamese3subjects và English list and/or, không collapse multiple terms; stopword and/or/not trong unknownword có thể cùngbannedlist. Không tái kiến trúc, không appotherfiles.

Testunknownacademic source phải mock route_structured_tool_query I/O lambdaNone như những testsactualget_context trước, không dựa stateDB thật. Thêm monkeypatch fixture vào newtest và patchIOonly; các actualstream/guard/source assertions giữ.
