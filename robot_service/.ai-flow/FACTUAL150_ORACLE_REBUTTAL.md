# Counterreview150 — không lấy advisory làm truth oracle

DeepSeek be84d551-b659-4102-96a1-78e977841b98/deepseek-flash11379tokens/stop/no truncation đã đọc đủ24responses. Nhiều finding sai, không dùng làm verdict:

- `pi ≡ 0 mod2pi` sai: pi ≡ -pi, nhưng không≡0. Fixedoffset không làm hai góc cách2pi thành hai cấu hình vật lý khác.
- 3Rstraightởoutertargetfixed: |sumLexp(iθ)|=sumL chỉ khi mọi khâu cùnghướngđích; q1fixedφ, q2=q3=0 modulo2pi. Quayq1làmendpointquay, khônggiữđích. Advisor “q1free/selfmotion tạiouter” sai, khôngsuyfiber dimensiontừJacobianrank ởcriticalpoint.
- Advisor quote `tanγ<=arctanμ` khôngcótrongactualwormrep1. Actual viết tanγ nhỏ hơnμ, tứcγkhônglớnhơnatanμ, nêurõapproximation. Hai dạng tươngđương trongphysicaldomain0<=γ<pi/2, khôngphảicounterexample. Cácchi tiếtpressureangle/lead phảiđượcđánhgiátheomôhìnhđãnêu, khôngtựthêmgiảthiếttoreject.
- `3vars4equations` chưachắcfalse: pose cóthểbiểudiễnx,y,cosφ,sinφ (3independent). Khônggán“4independent”khiresponsekhôngnói. Usualfullpose3Rregularatmost2 cóexceptiondegenerate; khôngchấpnhậnGemini“đúngtuyệtđối”. Heldoutfirsttwoequal/wristcenterzero kiểmexceptionnày.

Codex plainassert `review_oracle150.py` 3checksPASS: periodicity±pi/fixedoffset, outerq1movesendpoint, tan/atan equivalence. Lầnđầucheckradius đặtngoặc nhầm thànhdistance-target và đãsửatest; khôngđổimathoracle/expected, giữlịchsửtoolfailure. Khôngcoi3checks làappsemanticPASS.

Rule14only+reasoner2048: Codex đãđọccả24responses. Core2R/degenerate/unreachable/boundary/inertia/regular3R/PID/worm-ratioinsufficiency phùhợporacle; diễnđạt/format/extras vẫn làrisk cầnruntime/heldouts, không“allfactsabsolutePASS”. Rule15concisevariant cũngxong24/noerrors nhưnggeneralrep0 “haidấucủacosθ”mơhồ (đúngphải±acos), khôngtựchọnvìngắnđẹp.

Đangchạy `factual150_heldout.jsonl`24calls8unseencasesx3 trên frozenRule14only+reasoner2048. `probe_factual150_heldout.py --self-check`PASS analyticrefs: swappedlinksq1π/q2π; equalLinterior2; 3Rfullposewristcenter0continuouswithq3=-q1-pi; inverseinertia. Khôngsửaapp/threshold/gain/privacy. NếuheldoutfailgiữFAIL, khôngsửanguồn/fixtuređểqua.
