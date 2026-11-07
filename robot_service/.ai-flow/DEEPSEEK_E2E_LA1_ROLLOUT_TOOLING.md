# DeepSeek tooling — rollout E2E LA1 13/10/2026 13:01

Trang thai: `complete` (chi tooling, chua phat/live; chua build/install, chua cham Pi).

## File da doi

- `tools/e2e_la1_acoustic_run.py`: them `--backend-log`, `--output-dir`, `--accept-timeout`; tach hang so `SOURCE_DIR`; mo rong `--self-check`.
- `artifacts/deploy_20261008/communication_live_runner.py`: `collect(..., accept_timeout=DEFAULT_ACCEPT_TIMEOUT=20.0)`, ngat som theo elapsed monotonic; poll cadence 1s giu nguyen.
- `AI ADAM/tests/test_communication_live_runner.py`: 4 test tooling moi (default cu, timeout khong accepted, accepted den muon >20s, wrapper CLI validation).

## Acceptance da xu ly

- `--backend-log`: validate file ton tai TRUOC khi phat (`resolve_backend_log`); mac dinh giu log cu `log/backend_stdout_la1_acoustic_20261013_1210.log`.
- `--output-dir`: phai nam trong workspace (`resolve_output_dir`); `reserve_run_dir` lo tao thu muc con co stamp khi base da co file -> khong ghi de; mac dinh giu `HERE` cu.
- `--accept-timeout`: huu han trong `(0, 150]`, mac dinh 90s; wrapper truyen xuong `collect`; `0/-1/150.5/inf/nan/chuoi` deu bi tu choi bang `SystemExit`.
- Asset cau hoi tai dung `SOURCE_DIR` (constant rieng, bang HERE cu) nen doi `--output-dir` khong sinh lai mp3.
- `collect`: bo ngat cung `_ >= 19`; doi accepted theo elapsed that (`time.monotonic`), `time.sleep(1)` giu nguyen; ngat theo elapsed chi khi chua `voice_query accepted:` va khong input-blocked; het timeout -> `complete=false`, `0 ack_played`, khong duoc coi la PASS. `accept_timeout_s` duoc ghi vao `trial_result.json`/summary.
- Giu nguyen: exact-ID + subtitle, safety/guard, SSH pinned, source volume 1.5, S2 atempo 0.8, khong inject transcript/status, khong mo capture/observer, khong nhan doi collector hay hack code object.
- Khong sua backend/Flutter/Pi; khong tao hierarchy moi; runner giu CRLF, wrapper/test giu LF nhu truoc.

## Lenh + ket qua (venv `AI ADAM/venv`)

```powershell
$env:PYTHONUTF8='1'
$env:PYTHONPATH='D:\robot_service\AI ADAM;D:\robot_service\AI ADAM\src'
& 'AI ADAM/venv/Scripts/python.exe' tools/e2e_la1_acoustic_run.py --self-check   # self-check OK (exit 0)
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_communication_live_runner.py' -q   # 39 passed in 25.38s
git diff --check   # exit 0
```

## Lenh live de xuat (Codex chay sau khi build/install xong)

```powershell
& 'AI ADAM/venv/Scripts/python.exe' tools/e2e_la1_acoustic_run.py --scene S1 `
  --backend-log D:/robot_service/log/backend_stdout_la1_20261013_1301.log `
  --output-dir D:/robot_service/artifacts/e2e_la1_live_20261013_1301 --accept-timeout 90
```

## Blocker / rui ro

- Khong co blocker. Chua chay live, chua xac nhan backend PID 19960 bang chinh wrapper.
- `SOURCE_DIR` chi co `S1_source.mp3`/`S2_source.mp3`; `--scene S3` se synthesize gTTS moi (can mang) — chap nhan duoc, khong phai regression.
- Wrapper van la SYNTHETIC: ket qua live chi la bang chung collect, khong ket luan PASS E2E thay nguoi that.

