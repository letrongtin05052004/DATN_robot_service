# GPT verification65E — source và native actual WAV

GPT tự chạy approvedpytest (GPT4counterexamples + fallback/listener/phrase/transport/latency): **79passed**,2stdlibwarnings,3.77s. Sau65B180stestharnesshang và65C/65Dfail giữ evidence, không tínhPASS.65Eguardedexecutor thành công, chỉ helper+tests;listener65A giữnarrowgate. Không backend chạy khipytest.

Native SAMEcapturedWAV qua chính `transcribe_fallback`, vi-VN+sharedcatalogue; không standalonealgorithm thay helper, không phát/replay/queryinjection:
- resume63_capture/input_0001.wav:3.078s “Adam ơi, tôi điện tử có học bio cơ không?”
- resume62_capture/input_0009.wav:3.250s “Encoder khác cảm biến tiệm cận thế nào? Nói một câu ngắn.” Đủhai recognizedsegments.
- resume62_capture/input_0002.wav:2.969s “Adam ơi, mình hỏi ngôn ngữ lập trình cho trí tuệ nhân tạo robot chỉ nói tên.”

Rootcause nativeEOFcancel được xác nhận CancellationReason.EndOfStream rồi session_stopped.65Ekhông xem đó lỗi, nhưng chưa sessionstopped thìkhông trảpartial. Error/usercancel/NoMatch/deadline vẫnreject, singleflightcaller6s giữ. Đây không phải physicalE2E mới, chưaoverallPASS. MultipartVietnameseunknowncontext còn16GPTFAIL cần66.

Gemini direct9Router narrowcritique thànhcông: requestedag/gemini-3.8-flash-high, returnedgemini-3.8-flash-n,usageprompt4288/completion102/total4390,reasoning1396,finishstop. Nội dung nêu2rủiro: anyNoMatch cóthể bỏvalidphrases; emptyEOFcóthểfalsePASS. GPT phảnbiện: NoMatchreject là deliberatefullaudio-failclosedcontract (không chọnpartial khi chưa phânbiệt pause vsunknownspeech); giữchođếnkhi cóevidence cầnđổi. EmptyEOF đã có `if not recognized:returnNone`, nên finding2khôngđúngsource. Không sửa code theo speculation. Largehelperreview50stimeout giữ honeststatus; narrowcritique khôngphải Gemini chạytests hay finalreviewPASS.
