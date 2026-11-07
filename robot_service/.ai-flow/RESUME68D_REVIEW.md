CHANGES_REQUIRED

68C:107PASS4FAIL; metadata-chain GPTcase nayPASS. GPT tái hiện Gemini corefinding:2FAIL actualstream explicitunknown 'Ý tôi là trader' vàbare 'trader' giữPLCproposal cũ. Cần assistant pendingblock: sau pending_confirmation_reply(raw), nếu kết quả None thì pop proposed_term trên pending trước resolve/newunknown; giữ originalframe. Exactyes/no vẫn xử lýnhưcũ, newvalidproposal vẫnthếđược.

4newtransportFAIL khôngphải4productionbugs. Staletoken fixture đổi token trongcontextcallback trướcnative; publishguard đúng là bỏTOÀNbộpacket, nên assertion phải collected==[] (hiện assertcollected sai). Đổi token ở lầncontextcallback thứ2 thì kiểm rõ after-native; assertcallsSAMEWAV+no publish, không làm yếu stalegate.

3contextcounttests viết nhầm layer: mockassistant.stream_answer rồi đòibackendxóakwarg, trongcontractvalidation nằmtrongassistant/helper. Rewrite thành actualassistant.stream_answer với current_session, primaryunknown dnc, secondarycanonicalPLC, realpending originalbio-c, context_turn_count lenarchive+1/bool/-1. Assertno proposed_term, no fullframePLCrewrite, rawarchiveonce. Không thêm backendfilter vìtestđặt sai expectation; productioncore alreadychecks.

Process testemptygenerator làm outputguard sinh fallback rồi thật sự gọi download_tts cloud. Tất cả unitprocesschecks PHẢI mock I/O boundary backend.download_tts trả (b'dummy',{'provider':'mock'}) như existingtests/test_session_transport_20261017.py186,278. Không mock parser/guards/helpers. Maincallbacktestnohistorywrite cònPASS. Không livehardware/backend đangoff; không gọi native trongunittest. Ngăncloud mới quantrọnghơnxanhgiả.
