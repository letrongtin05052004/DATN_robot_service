# Native source120 — focused PASS, chưa integrated E2E

DeepSeek120 only nameprefixcallsite; Codex79PASS1.47s XML pytest_native120_focused.xml. Existing46native +33headchecks. Full1162540PASS vẫn only116, chưaclaimfull120. Không đổi defaultnative API/timeout/VAD/gain. Actualsame-WAV probe uses new transcribe_initial_evidence underone6sbudget:

```
capture114_plc065/input_0001.wav
raw: hiệp sĩ dùng để làm gì
actual fullvi: Khi bác sĩ dùng để làm gì?
head_candidate: {heard_term: hiệp sĩ, proposed_term: PLC, provider: azure_word_head}
elapsed:3.781s

capture112_terms065/input_0001.wav
raw: Thái Lan dùng trong robot như thế nào
actual fullvi: Thái Tan dùng trong robot như thế nào?
head_candidate: {heard_term: Thái Lan, proposed_term: Python, provider: azure_word_head}
elapsed:2.985s
```

Không ghép fullquestion giả, không aliasThaiLan/hiệpsĩ. Probe trên recording cũ khôngE2E. Nativewordboundary.64s thực. Listener/backend chưa gọi API mới; khôngclaimrobotđãngheđúng. AllG01–G12 OPEN, H3knowledge sai cònchưafix. Integrationthành121schemavalidation+122caller/transport/backend, mỗi batchownershipriêng, pendingoralyes reuse existing.
