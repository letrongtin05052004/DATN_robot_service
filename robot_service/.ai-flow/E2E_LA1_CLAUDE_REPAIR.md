# Claude — phương án tiếp khi chưa clear

Model subagent `ag/claude-opus-5-5-high`, tư vấn dựa trên source excerpts và log Codex/GPT6 cung cấp; tool Claude `aborted`, không có independent source read đầy đủ.

- S1: bỏ injection số ngành IUH trong domain synthesis; giữ structured official route và OutputGuard/approved source. Không nâng seed PENDING_REVIEW.
- S2: fixed 4s/2packet/30s/1MiB compatible-WAV coalescing trước STT; kiểm cancellation trong poll, trước STT, trước dispatch. Cancel trước STT: 0 STT/0 dispatch; cancel trong hoặc sau STT: không thể thu hồi STT đã gọi, nhưng phải 0 dispatch. Không fallback audio cũ.
- Queue bytes không có timestamp/session, state có thể đổi rồi về lại giữa polls. Vì vậy thiết kế sơ bộ không bảo đảm tách người/session; implementer/verifier phải chốt handling trước coding. Không biến limitation thành acceptance PASS.
- Blocker tool phải phân biệt: subagent JS `aborted`; CLI Gemini nói shell unavailable; MCP OAuth `token_revoked` là lỗi riêng, chưa chứng minh nguyên nhân của hai lỗi trước.
- Role files thật ở `C:/Users/acer/.codex/roles/`, không phải `.codex/agents/`. Catalog Gemini/Claude/DeepSeek đều khai báo shell_type=shell_command. Chưa có evidence permission/sandbox là nguyên nhân; không tự đổi config/quyền toàn cục.
- Bước tiếp: khôi phục phiên/tool-capable Gemini, kiểm ping/shell/read-file; coding agents tuần tự; backend giữ Gemini. Nếu cần auth tương tác/khởi động lại host thì yêu cầu người dùng, không tự đổi owner.
- Sau bàn giao: Codex tự chạy full backend/audio và Flutter audio-events regression, Gemini review logic; live S1/S2/S3 với người nói, ACK/subtitle theo session/turn. Chưa có live replay mới ở lượt này.

## Phương án cuối sau verification — thay đề xuất coalescing cũ

Claude nhận journal trực tiếp từ Codex chứng minh cap15s. Gemini đã sửa source local: S1 hai điểm prompt/correction; S2 chỉ MAX30s và tests. Codex final backend1321/audio124/Flutter33 pass, mutation về15s bị test18s bắt đúng; Gemini review tổng thể CHANGES_REQUIRED vì chưa live.

1. Xin chỉ định deploy riêng theo giới hạn skill/pipeline, xác nhận người vận hành sẵn sàng nói trực tiếp. Không tự đổi hardware, guard, seed, gain/routing/VAD.
2. Read-only xác minh runtime thực: Pi service audio-service, ExecStart `/usr/bin/python3 /home/pi5/Audio_service/main.py`, WorkingDirectory `/home/pi5/Audio_service`; PC PID18700 command Python312 `-u robot_backend.py`. Trước thao tác tương lai phải đọc lại PID/path/state, không dùng số PID cũ như target chưa kiểm.
3. So sánh config/backup: hiện read-only assignment diff chỉ MAX15→30, các assignment khác giống. Xác minh full diff (bao gồm multiline, newline/comments) và backup config runtime với hash trước khi copy; SSH host-key pin `.ssh_known_hosts`, alias robot-pi5. Nếu có khác ngoài scope thì không chép nguyên file.
4. PC source đã đổi nhưng process chưa restart. Trước rollout phải có backup/inverse patch chỉ hai hunk S1 đã kiểm, giữ mọi dirty edits khác; không rollback từ Git/reset/checkout để ghi đè user work. Dừng/khởi đúng process chỉ khi idle, giữ log cũ và ghi log mới riêng; xác minh PID/start-time/ports/WS, không mở cửa sổ tương tác.
5. Sau deploy được duyệt, verify Pi config30 được nạp, audio-service/mosquitto active, không loopback override; VAD180, silence2.2 và gain không đổi. Health check/import config không thay E2E.
6. Chạy live ba câu nguyên kịch bản trong `docs/test_E2E_la1.md`, lưu WAV đúng turn/metrics/STT raw/alternatives/confidence/normalized query, answer, session/turn, tất cả published audio IDs và ACK queued/playing/played, subtitle completed từng segment plus ảnh/video tablet. S2 cần câu dài hơn15s, dưới30s, nguyên đuôi “và vì sao”. S3 phải giữ đúng X03.01A/Nhà X/Lầu3.
7. **Codex sửa hai điểm acceptance trong đề xuất Claude:** S1 phải trả so sánh hai lĩnh vực và việc làm tham khảo đủ ý; fallback an toàn vẫn FAIL S1, không được coi PASS. S2 một input turn/WAV không có nghĩa chỉ một TTS segment/ACK; phải đủ ACK played cho mỗi published ID, không dispatch duplicate.
8. Source pending không được tự duyệt; có thể so sánh kiến thức chung mà không khẳng định curriculum/cơ cấu IUH. Replay/injected WAV là integration, speaker→mic giọng tổng hợp là SYNTHETIC/acoustic, không thay người nói thật. Mặt/nhiều người chưa kiểm phải giữ unknown.
9. Chỉ PASS tổng khi S1/S2/S3 mới đều đạt, còn lỗi thì gửi đúng evidence Claude và owner Gemini. Rollback chỉ file/patch backup đã xác minh, không chạm unrelated edits.

Hiện dừng trước bước2–9 vì chưa có chỉ định deploy và phiên người nói live. Không có deployment, live answer hay ACK/subtitle mới trong lượt này.

## Cập nhật sau rollout được phép — 11:52, 13/10/2026

## Phương án từ data acoustic mới — iteration25

Claude tư vấn trên source/log trích đoạn do Codex cung cấp vì shell subagent aborted, không coi là independent source read. Hai lỗi nội dung:

1. S1: `_resolve_deictic_followup` giữ mọi safety/core-query checks; khi câu hiện tại đã nêu explicit subjects thì không bắt nó kế thừa topic session cũ chỉ vì có “hai ngành này”. Gemini cần dùng nhận diện chủ đề sẵn có, kiểm route sau resolver; không miễn blanket cho câu bất kỳ có tên ngành.
2. S2: bỏ ưu tiên unconditional `is_ba_nganh_query OR` khi câu là generic domain comparison/advice. Không chèn `_verified_majors_correction()` định chế vào nhánh sources-cleared. Giữ OutputGuard và route official/approved; không duyệt pending seed. Xác minh domain flag đúng với mode trước coding.
3. Gemini sở hữu cả backend và regression exact cold-sessionS1, true orphan-deictic clarify, off-topic/injection checks, exact3major-adviceS2/provider giả khôngIUH, unsupportedIUH bị reject, officialroute unchanged. Codex/Gemini verification; sau sửa/reload mới acoustic lại S1/S2, mọi published IDs phải ACK/caption completed, số TTSsegment không cố định.

Vòng request hiện tại chỉ thu data E2E; chưa triển khai backend repair mới. S3 runtime đúng, collector late cutoff phải tách riêng khỏi lỗi ứng dụng. Báo cáo `artifacts/e2e_la1_acoustic_20261013_1210/REPORT.md`.

Claude nhận evidence mới: Pi config30 đã upload có backup/hash/full comparison, servicePID3625 mở mic production thành công. Backend restart bị tool POLICY REJECTED trước execution, PID18700 vẫn cũ; không đề xuất đường vòng. Người dùng cần tự đóng backend cũ/launcherPID25504 và mở lại bằng `D:\robot_service\AI ADAM\venv\Scripts\python.exe -u robot_backend.py`, **WorkingDirectory phải là `D:\robot_service\AI ADAM`** (Codex sửa cwd thiếu chính xác trong tư vấn). Chờ PID mới/ports/MQTT/tablet readiness rồi human S1/S2/S3; giữ acceptance nguyên và không coi synthetic là người thật.
