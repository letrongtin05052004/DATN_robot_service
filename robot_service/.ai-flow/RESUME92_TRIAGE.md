# repair92 — ranking lấy nhầm ngữ cảnh, không phải thiếu capacity

Actual91executor1FAIL441PASS21.56s, applyhelperbudget+recency+2cloudcallscount3 đúng. Vẫn thiếu24V trong firsttest; selectedRS422+2PLCpairs. Không tăngcountmù.

Codexspy actual keywords query Quay lại Encoder em chọn: nguồn và loại tín hiệu là gì?: chọn,encoder,hiệu,loại,nguồn,quay,tín,và. Old24V pair hits encoder,chọn,nguồn=3. RS422 pair hits encoder,chọn,tín,hiệu=4. PLCanswer hits và,tín,hiệu=3. Tie recency đánh PLC mới cao hơn Encodernguồn cũ. Tất cả rawguard/offtopic/internal=False; không phảiprivacydrop. Helperdùngsubstringkeywordmatching nên chỉtăngpairs không đủ.

Đề xuất boundedranking theo explicit technical anchors: queryword thuộc `_DOMAIN_CORRECTION_TOKENS` hoặc `_CANONICAL`, match Unicode wholeword/case-insensitive trong candidatepair. Ưu tiên anchorhits trước generalscore rồirecency. Có exactanchor thìeligible ngay cảgeneralscore1, tránhloạirelevantduynhất. Không forcealias/khẳngđịnhactualentityngoàilịch sử. AIanchor chỉkhiqueryviếtđúngAI, không dùngđạitừai. Không thay safefilter/security/privacy/rawarchive/rolepair/budget6000. Không thêmcataloghoặcdeps. Ceiling single-token anchors, genericwordrelevance chưasemanticretrievaltoànphiên.

Thử existingheldout4history: giữ đủ24V/RS422, budgetwholepairs, unsafeexclude, tiechrono. Thêmnegativewordboundary tránhSPLC/EncoderSuffix giảanchor. Gemini vàDeepSeekphảnbiện, Codex chốt không tăngscopeđộc đoán. BackendOFF/full90PASS2356, physical89FAIL vẫnOPEN.
