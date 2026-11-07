# Pronoun1 fresh INVALID — không chỉnh production theo diagnostic crop

User xác nhận đang nói chuyện quanhPi và yêu cầu tiếp tục, không yêu cầu đổiVAD/gain. Fullapp/source134logicPASS, helper133hashkhôngđổi. Pronouncontinuation trước đó giữ đại từ đúng, hỏi rõPLCdoPLCCLCconflict,chưafinalanswer. Freshpronoun1 dùng original3.672s,gain0.65once, wake thật, guardedoralPLCcorrectiononly/noauto-yes.

## Actual physical

`physical134_pronoun1` nativewake11:36:16, không xuất TURN evidence cho trial. SID sau đó được log trong goodbye thật11:40:07 là `session_20261019_113616_6d20aab9`, không dùng goodbye thay trialevidence. Driver0turns,COLLECT_ONLY,stderr `RuntimeError: No session-bound TURN evidence; no semantic verdict`. Khôngcorrection/recallđượcphát. Pi VADstart11:36:28 level509 >threshold199, floor66; reached30.0s ceiling11:36:58. Không thay cấu hình.

`capture134_pronoun1/input_0001.wav`:959532B,29.984s,479744frames,mono16kPCM16,RMS657.509,clippedsamples15. Googleunknown/retryskipkhôngeligible; listener xửlý9.625s,asks__clarify__11:37:08, không semanticquery. Captureflush150.115s,3validWAV,total72.928s/14ACK5outputs; haiWAVsau cũngngoàiscenariodriver, không tínhPASS.

## Native/âm học read-only

Lệnh root `AI ADAM/venv/Scripts/python.exe -X utf8 artifacts/session_context_20261018/probe_rich116.py artifacts/session_context_20261018/capture134_pronoun1/input_0001.wav`: fullWAV native detailednull/validfalse,6.016s. Không đủevidence phân biệt timeout/khôngnhận lời; không gọi null=silence.

Reuse `correlate_sync114.pcm` và `correlate_multi130.locate` trên originalpronounMP3vàactualWAV,downsample4kHz: sample2562=>sourceonset0.6405s,score0.502989704,spread0.01275s,anchors[(2606,.48076,0),(2562,.55917,1),(2555,.46904,2)],margin.50299,verdictAUDIO_ALIGNMENT_ONLY. Reference3.672s,record29.984s. Baanchor nhận ra nguồn test trong WAV, không suy mọi từ/tail/nguồn còn lại.

Offline diagnostic crop trongRAM frames[7040,75520) =0.44–4.72s,4.28s, cùngPCM/gain, bao nguồn0.6405–4.3125s cólead/tail. Không injectquery/audio vào production, không sửa raw/archive hay dùngcrop làmphysicalPASS. Native detailed2.719s,validtrue/complete_eoftrue/vi-VN, exacttext `Ai trong nhóm nên kiểm tra chương trình PLC trước khi chạy máy?`;13words hợp tickbounds. Phản chứng câu hỏi bịmất hoàn toàn/khôngthểnhận từWAV; chưa chứng minh toànWAV vì sao null.

Stats cùngWAV (numpyRMS/stdPCM16,512framechunk,so ngưỡng199 tạionsetkhônggiảngưỡng mọi thờiđiểm):0–5s RMS1527.356,medianframe707.687,98.718%frames>199;5–15s RMS262.195,median217.189,57.372%>199;15–29.984s RMS201.943,median158.943,36.538%>199. Chưa thẩm định bằngtai nguồn người/TV/nhiễu của từng đoạn, không suy chắc từ userconfirmation chung.

## Phạm vi kết luận

Trial INVALID cho pronounisolated acceptance; G10robustness vẫnOPEN, không xóa fail/history. Backend hỏi nói lại thay đoán là hànhvi an toàn. Khôngtăngdeadline6s/đổitimer/VAD/gain, khôngđưa cropvàoluồngruntime đểépPASS. Cần khoảng yên quanhPi đểsourcepronoun tách riêng rồi retryfresh; khôngforce reset khiuserđangnói. Codex/Gemini/DeepSeek phảnbiệntừevidence; chưaappbugđủcăn cứ đểgiao coding repair.

Gemini suppliedevidence đồngýgiữsoftware/quietretry; Codexbác causalclaimchắcASRrớtcontext/mictốt100%vìkhôngtrace/earvalidation. DeepSeek livevalid e29e33d0-814b-4956-869b-ff6f140cf5f2,deepseek-flash1873tokens/stop/truncations[] cũngđềxuấtquietisolatedretry,chưađủbuộcsửacode. Usergoodbye11:40:07/answer11:40:14, HTTPinactive11:40:33; launch freshphysical134_pronoun1_retry/capture134_pronoun1_retry, cùngnguồn/gain/guards,giữINVALIDcũ.
