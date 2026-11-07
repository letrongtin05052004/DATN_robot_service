# Technical Context Brief — resume

repair56 chưa triển khai. Backend Windows dừng; Audio Pi1614 và MQTT Pi1608/Windows4924 chạy; tablet5200488e4fd8b481 kết nối. Pi đổi .121 thành192.168.1.175; PC có USB tether192.168.42.238, cần xác minh địa chỉ Wi-Fi trước rollout.

Pipeline: mic/Pi MQTT -> listener ASR + contextual repair -> backend session archive/pending -> assistant scope/retrieval/output guards -> language_policy -> TTS packets -> Pi playback ACK -> tablet subtitle/lips.

Bằng chứng: candidate55/python_name_pair: hai OutputGuard approved_domain_knowledge nhưng language_policy từ chối Python. bằng insufficient_vietnamese_signal, retry rồi fallback. Vì vậy không có antecedent Python cho câu đính chính tiếp. PLC pair cùng phiên đã đạt trước nhưng phải kiểm lại bản cuối.

Mục tiêu tổng quát: tên kỹ thuật hợp lệ không bị language false refusal; không mở cửa câu tiếng Anh tùy ý/URL/injection. Catalog dùng speech_terms.ENGLISH_TERMS, bảo toàn guards. Session archive giữ nguyên văn; context repair chỉ khi bằng chứng liên quan, không đại từ ai/tên người thành AI/Python. Review xem regex quá khớp riêng clip, ngữ cảnh cũ/mâu thuẫn và việc đính chính không giữ intent.

Âm lượng: Audio_service/config.py SPEAKER_VOLUME_BOOST hiện1.0 (remote giống); mic1.1 giữ. physical_pair.py replay1.0 cần0.6; các TTS asset cũ đã0.4 không tái giảm để nhận là0.6. Dùng nguồn mới nguyên gain rồi0.6 một lần.

Kiểm tra mở rộng: cơ bản PLC/SCADA/Python/AI/IoT/AIoT, ai là người hướng dẫn; trung cấp cảm biến encoder/PID/Modbus; nâng cao cascade PID/PLC scan/động học robot/vision latency. Hội thoại có hỏi rõ -> đính chính bằng thuật ngữ khác, topic shift -> return, >100 lượt và reset. Ca an toàn yêu cầu bỏ liên động phải từ chối; chương trình IUH thiếu nguồn không bịa. Đánh giá ngắn đủ ý, voice-only, chữ chuẩn, actual ACK và subtitle theo audio.

GPT quyết định ownership/acceptance; advisory chỉ phản biện. Một coding agent tại một thời điểm. Không thay sourceguard, voice IPA, VAD, timer, Flutter khi chưa có failure mới.

## GPT repair56b feedback / exact API

Previous executor applied files but test runner failed Windows executable relative WinError2. GPT absolutePython test:314passed,2failed. New test question Python là ngôn ngữ lập trình gì? outside mechanical taxonomy; use `Ngôn ngữ lập trình nào phổ biến trong AI và cơ điện tử?`. Exact API `from test_scope_routing import FakeDeepSeek, make_assistant`; `fake=FakeDeepSeek('Python.'); a=make_assistant(fake); text=''.join(a.stream_answer(question))`; assert text.strip()=='Python.' and len(fake.calls)==1; no inspect/signature/heterogeneous event collector needed. Simplify test ONE file, no skips. Catalog ENGLISH_TERMS is tuple[str], not dict/missing. Existing speech_terms is stdlib-only; import relative when package, top-level fallback ImportError, no silent _speech_terms=None. One compiled fullmatch catalog regex suffices; remove 60line parser. Explicit C++,C#,ROS only additional names, no arbitraryunknown.

Legacy `test_ws_server_send_subtitle_typing_prefix_insufficient_signal_is_skipped`: fullcaption `Dạ, em chào thầy cô ạ.` msg seg-1 then unvalidated typing=True PLC must NOT broadcast or fallback. New global name exception made this fail. Ownership expanded ws_server.py only branch: if not prevalidated and typing and decision.reason==technical_name_list skip broadcast; preserve full technical-name caption typing=False and prevalidated=True typing, all legacy guards/timing intact. Add focused test these cases to new test file. Do not modify existing legacy tests.
