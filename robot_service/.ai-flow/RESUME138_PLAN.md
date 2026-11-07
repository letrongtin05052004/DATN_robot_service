# repair138 — new prefix path không nhận alias cũ

Native137117PASS1.59s, fullactualsuffix/case tests đạt. New2FAIL38PASS: old `_canonical_head_token` dùng canonical_correction_token có aliasblc→PLC, nên newmissingprefixpath cũngnhậnBLC. Contractmớicấm alias, không đổi behavioroldheadpath.

DeepSeeknativeonly thêm đúngguard trong `if used_missing_prefix`: actualhead.rstrip('.!?').casefold() phải bằngcanonical.casefold(), khôngthì returnresult khôngcandidate. Nhờ `_HEAD_TOKEN_RE` existingfullmatch chỉASCIIalnum vàoptionalpunct, khôngnewparser/catalog. Không sửa `_canonical_head_token` vìoldpathgiữ. Khôngđổitest/nativebudget/helpers/listener/backend. Validationexisting117+2negativeBLC=119expected. BackendOFF/MQTTgiữ, no deploy. Tăngiteration138vìactualnegativeFAIL.
