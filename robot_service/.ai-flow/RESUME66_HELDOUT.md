# Heldout tổng quát phát hiện trong lúc chờ repair65

GPT chạy actual stream_answer + FakeDeepSeek (không cloud/không audio injection):

- `tôi điện tử có học bio cơ không?` (đúng output Azure của realWAV) rồi `Mình nói là PLC.`: slot_matches=[], route đầu domain_synthesis không curriculum; lượt sau yêu cầu thuật ngữ/câu đầy đủ, không giữ intent.
- `cơ điện tử có học bi ô xi không?` rồi correctionPLC: sourceguard đầu đúng nhờ major, nhưng slot_matches=[] và mất frame lượt sau.
- Negative `cơ điện tử có học PLC và SCADA không?`: slot_matches=[] hiện đúng single-slot safety; không được biến đa thuật ngữ thành một PLC sau sửa.

Rootcause `_AVAILABILITY_SLOT` chỉ nhận catalogue multiword hoặc unknownASCIIoneword. Real STT có thể chia một thuật ngữ lạ thành nhiều tiếng tiếng Việt; current conservative grammar không nhận. Không thêm exact alias bio cơ=>PLC hoặc bi ô xi=>PLC. Cần bounded unknown phrase span 1–3/4 từ cho availability frame, tránh conjunction/list/multiintent, giữ original text và allow spoken clarification. Sourceguard academic điện tử dùng cùng slot không được bypass bởi unknownmultiword. Chỉ sửa sau executor65 bàn giao, ownership riêng helper/tests và classifier nếu thực sự cần. App chưa sửa, chưa physical verdict.
