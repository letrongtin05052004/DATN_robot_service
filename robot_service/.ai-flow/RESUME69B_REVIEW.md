CHANGES_REQUIRED

69B175PASS1FAIL; NEW transporttest 'test_recall_then_known_correction_full_frame' lạiexpectnativecandidate cho primaryKNOWNPLC trái contract. Không sửaproduction đểgọinativeknown. Đổi testnày thành actualassistant flow seed via stream(firstbios), actualrecallquery, knowncorrection via actuallistener rawPLC phải nativecalls==[], then actualassistant.stream_answer(envelope)last_resolvedfullframe. Có thể actualassistant3turn riêng vàlistenerzero-call riêngđềuđược; cấmassertnativeknowncandidate. Test hiện chỉaddassistantfake 'Bạn đã hỏi...' khôngactualrecall vàkhôngcore, nên không chứngminhđúngtên.

GPT independentreview69 thêm actualrecallthenknowncase FAIL1/9PASS, helper find_adjacent_single_slot_intent chưaskiprecall_meta (69B saiddone nhưngkhôngdiff). Sửa3line latestuserloop `if turn.get('kind') == 'recall_meta': continue`, trước chọnlatest. Khôngskipgenuinenewtopic/social. Nếumetadata-basedpreviousconfirmedcase thì last_query unchangedbyrecall currentlytrue, giữchecks.

Newtest unsafe actualstream tênnhưng gọihelperwithallFalse giảvôích; GPT actualunsafehistorytestđãPASS, replace NEWtest dùng actualmake_assistant+streamunsafe/recallnoquote. Preserve sourcefilteroldtestPASS.

NativeSAMEWAVdiag68input4viSCADA =>Mình nói là SCADA.3.532s; input2standardPLC =>None6.016s deadline, khôngclaimsameaccuracyalways. Khôngphátâmtrongdiag/khôngE2E. Noalias, noVADgainchange.
