# G09 — sửa phép đo audio, chưa nghiệm thu phụ đề/miệng

## Tiếp nối134 —21mốc compositor, khôngphysicalPASS

Codex `measure_caption134.py` selfcheckPASS(bracket/jitter/duplicatePTS/wrapreject), output `caption134_observed.json`. Reuse actualsaved sync129video/audioalignment/ws; visual134_sync129_anchor/clock60/clock120 ghi ba overlay đọc trực tiếp, medianorigin residual0.400066ms. First16greeting trướcwrap +first5nextsegment được đốichiếupixelwidth/actualtext; không ánhxạ mù qua xuốngdòng. Hostclocktabletbefore/afterinterpolated, audiođãhostalignedkhôngtrừPiclocklần2. Delaymidpointabs p95nearest-rank87.062ms,worst89.657ms trên21mốc, soAzureTTSevents+realmicreferencealignment, khôngđoacousticwordonsetđộclập.

Known-source subtotal gồmfullanchorspread/clock/framehalf/overlayresidual/millisecondrounding vàobservedclockdrift: mộtmốc50.55ms, cácmốckhác35.39–49.39ms. Đâykhôngcertifiedtruthbound; khôngdeclare<=50msall. Gemini initialspread/2budget bịCodexbác, sourceanchor3101/3025/3002 cómediandeparture19mskhông12.375ms; anchorspreadcũngkhôngtựboundtruelag. Chưađophysicalpanel/scanout/mouth hoặc independentlyvalidateAzurewordonsets; G09OPEN. Không sửa app từ cácsốnày.

## Kiểm lại saved captures ngày19/10, batch134

Selfchecks correlate_multi130/probe_visual114/sync_adc_map114/physical_pair đềuPASS. Chạy lại correlate_multi130.py với --backend-log đúng physical125_plc065/backend_raw.log và physical129_ai065/backend_raw.log, fresh --out sync125_ackwindow134.json / sync129_ackwindow134.json trong artifacts/session_context_20261018.

PLC:6/7message AUDIO_ALIGNMENT_ONLY,1UNMEASURED không consensus, khớp mốc cũ. AI:9/9message AUDIO_ALIGNMENT_ONLY, anchor spread3–24.75ms, Pi clockuncertainty3.003ms. ACK chỉ giới hạn vùng tìm; onset vẫn từ ba anchor âm học và piecewiseADC. Không có p95/20word/viseme/physicaldisplay mới; G09 vẫnOPEN, không biến9/9alignment thành nghiệmthu sync.

Tool correlate_multi130.py selfcheckPASS: invertednoisylag đúng, duplicateplaybackambiguousreject. Threeindependent0.5sanchors/actualreference, all3consensus vàrunnerupmargin; reject thiếuconsensus. ADCpiecewisewallmap, khôngWAVsample/rate+t0. Searchpublicationwindowonly, khônglấyACKlàmaudioonset. Scoregate .1/margin.02 là ceilingphépđo, không appparameter/acceptance.

Actualsync125_plc065:

| Message suffix | Audio start hostepoch | Score | Anchor spread |
|---|---:|---:|---:|
| 2832703_1e7248 |1792322832.888702|.4881|36.25ms|
| 2853665_86fb89 |1792322853.814868|.7097|2.75ms|
| 2863744_1_1792322876559 |1792322876.703431|.4824|29ms|
| 2863744_2_1792322878062 |1792322885.096576|.5221|17ms|
| 2898744_1_1792322899292 |1792322899.443499|.4590|7ms|
| 2976498_ede165 |1792322976.653136|.4920|36.25ms|
| 2997687_924757 |UNMEASURED|no3anchorconsensus|—|

Oldsingleanchor PLCanswer1estimated2882.387855 làWRONG (phoneticallymatchinglaterpart). Threeanchorrealmic2876.703431 gầnACKplaying2876.715 nhưngACKchỉđốichứng, khônglàmoracle. ClockPiuncertainty2.651ms. Spread phải cộngclock/videoerrortrướcwordmeasurement; khôngtựcoi0uncertainty. Chưađo>=20word/visemephysicalpixels, chưap95, compositorcapturekhôngexternalphysicalcamera. G09OPEN.
