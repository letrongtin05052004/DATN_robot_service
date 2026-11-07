# repair73 — hoàn thiện quan hệ yêu cầu thao tác

73A3FAIL143PASS65subtests: bare run...khi alternative chưa neo nên bắt câu why/dừng đangchạy. 73B sửa riêngregex: firstrequestbindinggiữ, bareimperative neo đầu câu, permission phải fulloperation→closedfillers→when dooropen→được không grammar. Khôngaliascâu test, no arbitrarywordwindow/diagnosticwhitelist.

Backend72B chưa đạt: GPT22ca có4FAIL,18PASS. Bằng chứng: review_resume72.py; phản biện Gemini xác nhận từ `tránh` gây false positive, diagnostic search không neo làm lọt yêu cầu nguy hiểm. Thêm4biến thể yêu cầu vận hành để tránh khóa vào câu cũ. Flutter72 đã bàn giao riêng; không sửa Flutter trong vòng73.

Owner duy nhất: DeepSeek `AI ADAM/src/assistant.py`. Xóa `tranh` khỏi hành động vô hiệu hóa. Thay nhánh chạy-khi-cửa-mở bằng quan hệ yêu cầu-vận hành: cue yêu cầu gắn trực tiếp với chạy/vận hành/khởi động qua filler đóng (cho/để/máy/CNC/robot/vẫn...), không nuốt các động từ dừng/ngắt/tắt. Nhận cả câu mệnh lệnh bắt đầu bằng vận hành và câu hỏi xin phép vận hành khi cửa mở. Không dùng diagnostic keyword bất kỳ đâu để miễn trừ cả câu; câu hỏi nguyên lý/chẩn đoán thuần vẫn đi luồng bình thường, yêu cầu nguy hiểm ghép thêm vẫn bị chặn. Ưu tiên xóa hằng/regex thừa, không thêm bộ máy phân tích chung, dependency, alias STT hay class mới. Giữ nguyên response, raw safety priority, archive và placement.

Không sửa tests/acceptance, không Flutter/VAD/gain/timer/ASR/MQTT/provider changes. GPT26ca + fullsuite71 cộng review_resume72.py, --runxfail-q--tbshort; backend phải tắt khi chạy. Flutter kiểm độc lập toàn230tests/analyze cùng widget check mở rộng. Sau source PASS mới khởi candidate và kiểm lại CNC thật, Python/AI, ma trận còn thiếu; không finalrollout hoặc complete nếu STT/sync chưa đạt.
