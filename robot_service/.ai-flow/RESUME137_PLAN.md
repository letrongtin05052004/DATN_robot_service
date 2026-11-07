# repair137 — actual whole suffix, không dùng words thay transcript

Native136115PASS1.62s, nhưng Codexnew2FAIL36PASS: actualtranscript `Scarder giám. sát...` với wordlistkhôngdot lọt vìtokenizerxóadot; case `Giám sát...` bịrejecttrái normalizationcontract. Khôngdeploy, backendOFF.

DeepSeek soleowner `AI ADAM/src/azure_stt_fallback.py`, chỉ `_missing_prefix_head_len` và xóa `_raw_evidence_tokens` unused. So suffix từ actual `transcript.split(None,length)` chứkhông reconstructtừwordlist. Wholetext casefold/whitespace collapse/terminal.!? trimONLY, không xóa internalpunct/dấuâm/số/phủđịnh. Prefix từ actualtranscript phải1–4isalpha words/no names/pronouns/canonical/compound và correspond cùng lengthwords đãvalidate. Crop offsetvẫnflat[length] từactualnativeboundary. Existinggrammar/defaulthead/deadline/schema giữ. Thayđổikhoảng10–20lines, khôngrewritefullnative.

Tests gồm mới38checks+oldnative79, sourceGemini suppliedexcerpt review; khôngoraclerelax/skip. Xóaunusedfunctionđểtránhparser thứhai. Validationexactargv135nhưngXMLpytest_native137.xml doCodex. Iteration137doactualsource/testFAIL. SauPASSmớihelperintegrationbatch; allG01–G12OPEN.
