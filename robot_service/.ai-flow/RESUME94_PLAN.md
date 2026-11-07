# repair94 — xóa lỗ hổng cửa sổ archive/recent, không đảo thứ tự prompt

Baselinepure94 trước mở rộng actual4FAIL3PASS0.52s: với0/1laterpairs trả[], 2laterpairs chỉ24VthiếuRS422, currentuserchưaanswer làmcảrecentcontext rỗng. Sourcehelpercutoff<=6 vàslice[:-6] so với domainrecent4messages tạo khoảngmù. Source93fullđang chạy; không sửa khi chưa xong.

Baselinepipeline94b bị confound: hai câu Encoder standalone bịscope từchối trước khi lưutechnicalanswer. Codex bổ sung `trong robot` vào fixture đểtách scopekhỏi memory; giữ toàn bộ assertions. Lỗi standaloneEncoder tách thành review_component_scope95.py, khôngxóa hoặccoiđãPASS. Full93actual2364PASS132subtests4oldskips157.99s; chạy94c baseline trước executor.

Ownership DeepSeek helper+assistant chỉretrieval/ghépprompt. Helper bỏ cutoff<=6 (vònglọc properrolepairs đã skipincomplete), tìm toàntranscript thay[:-6]. Giữ filters/raw/budget3pairs6000chars/recency/anchors. Nếu query cóexplicitanchors, candidate phải có ít nhất một anchor để không lôi PLCtừgeneralkeywords vàoCNC mới; khônganchors giữeligibility cũ.

Assistant._deepseek_messages: khi archivehistory khôngrỗng, dùng archivehistoryđãchronological làm context; chỉ fallback domain_messages verified khi archivehistoryrỗng. Hai nhánh domain và non-domainselfref hiện gộp archive+domain gâytrùng/đảo thứtự khiarchiveđãquétrecent, nên đổi2điểm thànhchọnarchive OR verifieddomain. Không dùngmessageIDs khôngtồntại hoặcnormalize rawđểdedupe, khôngđẻmergehelper. Rawarchive giữmọilượtthựctế lặp lại; chỉprompt retrieval đượcbudget, không sửa audit.

Giữ _verified_domain_history và stateNoneprivacyguard; không gửi unsafe/internalsource hoặc thayroles. Tests review_history_short94.py gồm5 độdàiphiên,bỏdởcurrentuser,safeexclude,explicitnewtopic,fullfakeproviderpipeline: đủ24V/RS422 mỗiassistantpairmộtlần, chronologic. Gemini nhậncritique; không coi advisory địnhnghĩaacceptance hoặc toolabortlàtest. Cùnghistorylong8tests+regressiontopics/followup/sourceguard, Codexactualverification vàfull trước candidate.

Ceiling còn: normalizedmetadata/multiwordentities/generalrelevance và >100physical/reset/noise/sync chưaPASS. KhôngclaimmọiwordnạpvôhạnLLM hoặcallmemoryDONE. Giữgain0.65/mic1.1/MQTTaudio, backendOFF; khôngASR/IPA/VAD/timerchange.
