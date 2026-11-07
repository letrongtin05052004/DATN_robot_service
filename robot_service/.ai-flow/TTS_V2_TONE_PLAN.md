# Tone V2 — yêu cầu mới ưu tiên

User muốn đúng mức adam-tone-demo-v2, không cấu hình nhẹ từ task trước.
Yêu cầu này thay giới hạn prosody cũ của TTS_SINGLE_VOICE_PLAN.md, không thay một giọng.

Technical Context Brief: user_affect.py giữ profile/guard runtime và clamp chung;
tts_stream.py gọi clamp trước Edge/Azure REST/native SSML, không cần sửa adapters.
get_voice_style_for_emotion có guard cũ vui8/4, buồn7/2 làm giảm tone phải sửa.

## Hợp đồng
- happy +16%,+12Hz; sad -18%,-10Hz; surprise +4%,+22Hz, volume+0%.
- Clamp rate [-18,+16]%, pitch [-10,+22]Hz; giữ ASCII integer,32char limit,
  malformed =>neutral. Bỏ trần10/4 cũ để không cắt profile người dùng đã chọn.
- HAPPY/BIG_SMILE/CELEBRATING dùng đúng happy; SAD dùng sad; SURPRISED/AMAZED
  dùng surprise. Happy guard trả profilehappy, sad+EMPATHETIC/REASSURING/SAD
  trả profilesad; fear giữ tone nhẹ hiện có, không thay logic facial emotion.
- Giữ duy nhất vi-VN-NamMinhNeural trong mọi adapter/retry/fallback/timing.
  Edgevolume+0%/Azuredefault, giữ bảo vệ voice/text injection, IPA và fail-closed.
- Chỉ sửa profile/guard và test mong đợi. Không viết lại hội thoại thành lời thoại demo;
  V2 có lời thoại riêng góp phần diễn cảm, không sao chép câu 'Adam buồn' vào runtime.
- Chỉ logic offline lần này, không synthesize/deploy/restart/phát trên robot.

## Ownership/validation
GPT điều phối/kiểm cuối; Gemini phản biện read-only; DeepSeek sole coding qua
native guarded executor tuần tự, giữ hash/dirty changes. Không đụng STATE/PLAN taskkhác.
A: user_affect.py + test_user_affect.py + test_scenario_distribution_and_voice.py.
B: test_affect_tts.py: cập nhật kỳ vọng clamp mới và test golden V2 qua adapters.
Cuối: 14 modules offline_pytest.py đã chặn socket, bỏ chỉ2bootstrapcalls ởharness.
