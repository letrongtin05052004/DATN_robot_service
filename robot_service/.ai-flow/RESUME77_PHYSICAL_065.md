# Kiểm thực tế hai gain0.65 — 18/10/2026

## Đã nạp

Adam speaker0.65, peerffmpeg0.65 đúngmộtlần từ originalgain1. Mic1.1,VAD/timer/IPA khôngđổi. Pi configbackup `/home/pi5/Audio_service/config.before_gain065_20261018.py`; diffremote chỉmộtdòng. ConfigSHA256 `D3BD0ACB343038BF26598E56E9DF39F63F71A1851AB318506B3A50F9A3BEFEF8`. MQTT giữactive. Audio59PASS+6subtests; physical_pair --self-checkPASS. Tablet1.0.16+23đãcài; IPcũ192.168.42.238mấtkếtnối, chọnADBReverse127.0.0.1quaUI,WSconnected.

## Lượt thật không đạt

`standard77_gain065`: tablet chưaconnected,nativewakefail,0TURN; khôngSTT/memoryverdict.
`standard77b_gain065`: greetingplayed, sourcePLCkhôngcóacceptedTURN, idle45sexpired; khôngmemoryverdict.

`standard77e_gain065`: baTURNthật cùngsession `session_20261018_132837_2eaaae47`, nguồn syntheticAzureHoaiMysharedIPA, loa–mic thật, khôngngườitrựctiếp. Published/playedđủ nhưng deliverykhôngphải semanticPASS.

| Intended | Raw STT | Actual answer / verdict |
|---|---|---|
| PLC dùng để làm gì? | CNC dùng để làm gì | Giải thíchCNC; FAIL nhận thuậtngữ |
| Python dùng trong robot như thế nào? | thường dùng trong robot như thế nào | Hỏi rõ đốitượng bằnglời; FAIL nhậnPython, không có bằngchứngmemoryfail |
| AI giúp robot nhận dạng vật ra sao? | robot nhận dạng vật ra sao | Giải thíchcamera/thịgiác/mạngnơron; nội dungcóliênquan, không chứngminhngheđúngAI |

## Phân tách nguyên nhân

Capture77d5WAVvalid,6ACK,2outputmetadata,150.174s; observerhếttrướcturnAI, khôngbịaactualAIWAV. Mộtobserver77đầu bị timeouttool/orphan,4filetrống; khôngdùngnghiệmthu.

ManualsameWAVinput0002: rawtnc,alternativesCNC/pnc/PNJ/tn-c; repairtựchọnCNC(conf0.95). Đây làbugguard, heldout78táihiện7FAIL13PASS. AzureSAMEWAVPLC1.390s. Ca manualngoàiphiên nên khôngmemoryverdict.

Activeinput0004: GoogleCNC, AzurePLC1.375s; lệchprovider cóthật, canonicalprimarywrongkhôngđượcrepair78giảiquyết.
ActivePythoninput0005: Google'thường...',Azure'Thần...'1.375s. CleanPythonoriginalgain0.65Azurecũng'Thần...'; cleanAIoriginalAzure'Hãy giúp...'. Vì vậy khôngquylỗichỉmic/VAD vàkhôngkhẳngđịnhAzureluônđúng. Chưađánhgiánghetrựctiếpâmnguồn; cleanASRfailkhôngtựchứngminhphátâmnguồnsai.

Nguồn/evidence: `artifacts/session_context_20261018/{standard77e_gain065,capture77d_gain065,native77_samewav.jsonl,native77_active_samewav.jsonl,native77_clean_python_ai.jsonl}`. Khôngsửaprovenancehistoricalreplay_gain0.8trongfolderoriginal; driveractual77ghi0.65.

## Review phụ đề

Gemini read-only76báo11/11segmenthasTimeline,khôngfullcaptionfallback, cówords/visemes; GPT77greetinglogcat xácnhậnbuffered→timedstart→completed9700ms. Đây làbằngchứngluồngtimer, khôngphảiđođộlệchâmthanh–miệngvậtlý. Khôngchấpnhậnquykếtjitterdoschedulerchỉtừreceipts. Matrix/canonicalwrong/termelision/sync thật vẫnOPEN.
