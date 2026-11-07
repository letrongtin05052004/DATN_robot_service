# Lọc nhiễu micro trước STT

Tài liệu này mô tả luồng giảm nhiễu nền cho WAV gửi speech-to-text (STT) trên Pi `pi5@pi5.local`, thư mục `/home/pi5/Audio_service`. Mục tiêu là làm nền sạch hơn mà không che PCM hỏng, không ghi đè mẫu giọng người dùng và không hứa loại sạch 100% nhiễu.

Kết nối dùng hostname Avahi mDNS `pi5.local` thay cho IP cố định, kèm host key alias riêng của repo để không phụ thuộc lease IPv4 và không đụng tới key global chưa xác minh.

## 1. Luồng xử lý

1. **Capture 16 kHz mono PCM16.** ALSA chuyển luồng vật lý 48 kHz stereo thành 16 kHz mono trước khi vào Python (`HW_SAMPLE_RATE=16000`, `HW_CHANNELS=1`, `HW_FORMAT=S16_LE`). WAV/STT cũng dùng 16 kHz mono PCM16.
2. **Gain nhẹ `MIC_GAIN=1.1`.** Chỉ khuếch đại nhẹ, không bù các mẫu đã bão hòa.
3. **VAD thích nghi.** Ngưỡng im lặng cập nhật theo noise floor (`VAD_NOISE_MULTIPLIER`, `VAD_NOISE_MARGIN`, `VAD_THRESHOLD_CEILING`, `VAD_ADAPT_ALPHA_UP/DOWN`). Startup lấy mẫu ambient sạch để khởi tạo; khi idle khoảng 1 giây sạch và đã qua tối thiểu 30 giây, profile được làm mới để theo môi trường. Không warmup chặn thu trước mỗi câu.
4. **Guard bão hòa PCM.** Kiểm tra mẫu clipping trước khi lọc. PCM bão hòa ngẫu nhiên do I²S/ALSA không thể chữa bằng denoise; guard phải chạy trước và có thể drop đoạn lỗi.
5. **SoX `noiseprof` + `noisered 0.20`.** Sau guard, recorder tạo profile tạm riêng cho mỗi instance từ PCM nền 16 kHz mono (chỉ mẫu không clipping, gần noise floor, không lấy speech candidate). WAV được đóng gói trước, sau đó `apply_sox_noise_reduction` chạy `noisered` mức `0.20` (`SOX_NOISE_FACTOR`) trên WAV đó trước khi gửi MQTT.
6. **File tạm và fallback raw.** SoX ghi ra file tạm vì WAV header qua stdout không seek được. Kiểm output là WAV 16 kHz mono PCM16, thời lượng lệch không quá 0,1 giây. Nếu SoX lỗi, timeout, profile thiếu/sai hoặc output hỏng: trả WAV gốc (raw), không gửi file rỗng. File tạm xóa khi đóng recorder.

## 2. Vì sao không dùng profile cũ

`noise.prof` hiện có từ 18/9/2026 được sinh từ `noise_sample` 48 kHz stereo. Profile này không tương thích WAV 16 kHz mono: khi chạy `noisered`, SoX v14.4.2 bị **segfault**. Vì vậy profile cũ **không bao giờ được tái sử dụng**; recorder luôn tạo profile động 16 kHz mono riêng. `NOISE_PROF_PATH` chỉ giữ để tham chiếu, không xóa file.

## 3. Cấu hình liên quan

- `ENABLE_NOISE_REDUCTION` (mặc định `True`): bật/tắt lọc.
- `SOX_NOISE_FACTOR = 0.20`: mức `noisered`.
- `MIC_GAIN = 1.1`: gain nhẹ.
- `HW_SAMPLE_RATE=16000`, `HW_CHANNELS=1`, `HW_FORMAT=S16_LE`: định dạng capture.
- `SAMPLE_RATE=16000`, `CHANNELS=1`, `FORMAT_SAMPLE_WIDTH=2`: định dạng WAV/STT.

## 4. Kiểm thử A/B trên Pi

Dùng file `/home/pi5/Audio_service/test_record.wav` làm nguồn, **không ghi đè file gốc**. Tạo mẫu nhiễu/profile tạm 16 kHz mono trong `/tmp`.

Thu `arecord` trực tiếp từ `boosted_mic` sẽ xung đột với `audio-service.service` đang giữ thiết bị ALSA. Phải tạm dừng service trong lúc capture và bảo đảm service luôn được khởi động lại kể cả khi lệnh lỗi. Bọc toàn bộ phần stop/capture/profile/noisered/soxi trong một subshell `( ... )` với `trap ... EXIT`; subshell kết thúc là service được `start` lại ngay, không phụ thuộc việc người dùng còn giữ terminal hay không:

```bash
# 0) Vào thư mục và kiểm tra file gốc
cd /home/pi5/Audio_service
soxi test_record.wav

# 1) Subshell: stop service, capture, tạo profile, denoise, kiểm tra.
#    trap EXIT trong subshell bảo đảm start lại ngay khi subshell kết thúc,
#    kể cả khi arecord/sox/soxi thất bại.
(
  set -e
  sudo systemctl stop audio-service.service
  trap 'sudo systemctl start audio-service.service' EXIT

  # 2) Tạo noise sample tạm 16 kHz mono (3 giây ambient, không speech)
  #    Lệnh arecord đã kiểm thử trên Pi:
  arecord -q -D boosted_mic -f S16_LE -r 16000 -c 1 -d 2 /tmp/denoise_ambient_16k.wav

  # 3) Tạo profile tạm từ noise sample
  sox /tmp/denoise_ambient_16k.wav -n noiseprof /tmp/noise_16k.prof

  # 4) Chạy noisered 0.20 ra file tạm, KHÔNG ghi đè bản gốc
  sox test_record.wav /tmp/test_record_denoised.wav noisered /tmp/noise_16k.prof 0.20

  # 5) Kiểm tra định dạng và thời lượng
  soxi /tmp/test_record_denoised.wav
  soxi -D test_record.wav
  soxi -D /tmp/test_record_denoised.wav
)

# 6) Nghe đối chiếu (không sửa file gốc)
aplay test_record.wav
aplay /tmp/test_record_denoised.wav
```

`trap ... EXIT` bên trong subshell bảo đảm `audio-service.service` được `start` lại ngay khi subshell kết thúc, kể cả khi `arecord`/`sox`/`soxi` thất bại. Không dùng `test_record.wav` làm đích ghi.

Kỳ vọng: cả hai file là 16 kHz mono PCM16; thời lượng lệch ≤ 0,1 giây; nghe thấy tiếng giọng không bị mất hoặc méo quá mức, nền giảm. Nếu SoX segfault hoặc output sai định dạng, dừng và kiểm tra lại profile (phải là 16 kHz mono).

## 5. Rollback

Tắt lọc và khởi động lại service:

```bash
# Trong Audio_service/config.py đặt:
# ENABLE_NOISE_REDUCTION = False
sudo systemctl restart audio-service.service
```

Khi tắt, WAV raw được gửi nguyên trạng; guard bão hòa và VAD vẫn hoạt động.

## 6. Giới hạn

- Không bảo đảm loại sạch 100% nhiễu nền.
- Không khắc phục được PCM thô bị bão hòa ngẫu nhiên (I²S/ALSA); guard chỉ phát hiện và drop, không sửa mẫu.
- Chỉ số dBFS giảm là proxy mức âm, không phải điểm chất lượng STT.
- Chất lượng phụ thuộc môi trường, vị trí mic và profile ambient tại thời điểm thu.

## 7. Kiểm thử nghe STT

Sau khi bật lọc, gửi một câu nói rõ qua luồng STT và kiểm tra:

- Nội dung nhận dạng khớp với câu nói.
- Không có khoảng lặng giả hoặc mất từ do VAD.

## 8. Ổn định lâu dài

Cấu hình đang chạy trên Pi `pi5@pi5.local` được giữ nguyên qua restart service và tự phục hồi khi lỗi đọc mic tái phát. Cấu hình `/etc/systemd` và `/etc/asound.conf` đã được cài đặt để bền vững và đã được kiểm chứng qua ba lần reboot thật tuần tự ngày 2026-10-06 (xem mục 9):

- Nguồn: Mic Boost 10 dB, `MIC_GAIN=1.1`, SoX noise factor 0.20.
- Card ALSA dùng ID tượng trưng `sndrpigooglevoi` (không hardcode `card 2`) trong `/etc/asound.conf`, mixer init và playback output.
- Service khởi động qua systemd (`alsa-mic-init.service` + `audio-service.service`).
- `record_phrase` đóng stream lỗi sau số lần `stream.read` liên tiếp có giới hạn, bỏ câu đang thu và mở lại ở lần thu kế tiếp; worker retry có delay khi lần open đầu thất bại thay vì dừng thread.

### Lệnh kiểm tra

```bash
# Service đang active
systemctl is-active alsa-mic-init.service audio-service.service

# Mic Boost và mixer
amixer -c sndrpigooglevoi sget 'Mic Boost'

# Config khớp repo (so sánh sha256)
sha256sum /etc/asound.conf
sha256sum /home/pi5/Audio_service/asound.conf

# Log chất lượng và profile sau restart
journalctl -u audio-service.service -n 200 --no-pager | grep -Ei 'quality|fault|profile'
```

### Rollback an toàn

Trước khi deploy, backup từng file và cấu hình hệ thống vào thư mục backup thực tế `/home/pi5/Audio_service/.backup-stability-20261006`:

```bash
sudo cp /etc/asound.conf /home/pi5/Audio_service/.backup-stability-20261006/etc-asound.conf
sudo cp /etc/systemd/system/alsa-mic-init.service /home/pi5/Audio_service/.backup-stability-20261006/etc-alsa-mic-init.service
```

Nếu smoke test thất bại, khôi phục backup rồi restart theo thứ tự an toàn: dừng `audio-service` trước để không còn tiến trình nào đang capture mic, sau đó restart ALSA mic init, rồi mới start lại `audio-service`:

```bash
sudo cp /home/pi5/Audio_service/.backup-stability-20261006/etc-asound.conf /etc/asound.conf
sudo cp /home/pi5/Audio_service/.backup-stability-20261006/etc-alsa-mic-init.service /etc/systemd/system/alsa-mic-init.service
sudo systemctl daemon-reload
sudo systemctl stop audio-service.service
sudo systemctl restart alsa-mic-init.service
sudo systemctl start audio-service.service
```

Không restart đồng thời `alsa-mic-init.service` và `audio-service.service` khi init còn đang capture mic.

### Giới hạn

- Không bảo đảm loại sạch 100% nhiễu, đặc biệt khi nguyên nhân là PCM thô bị bão hòa ngẫu nhiên (I²S/ALSA).
- Chưa soak nhiều ngày; cần log raw RMS/clip ở lần fault thật để chẩn đoán tiếp.
- Không reboot Pi khi robot đang hoạt động.
- Không có file rỗng/hỏng được gửi khi SoX lỗi (fallback raw).

Nếu không nghe đối chiếu được giọng người, ghi rõ chưa thể bảo đảm chất lượng STT; không gọi là sạch 100%.

## 9. Bằng chứng reboot thật ngày 2026-10-06

Ba lần reboot tuần tự bằng `sudo -n reboot` trên Pi, mỗi lần chờ Pi quay lại qua `pi5.local` rồi kiểm tra lại toàn bộ cấu hình. Ba boot ID khác nhau xác nhận đã reboot thật:

| Lần | Boot ID | Wi-Fi | IPv4 |
| --- | --- | --- | --- |
| 1 | `12563606-3265-431d-9360-7852dd8c8ced` | `THINO COFFEE` | `192.168.1.144` |
| 2 | `32576911-3d89-4a7a-89b0-0f03b8b36d8d` | `THINO COFFEE` | `192.168.1.144` |
| 3 | `122c8f34-fcf9-4650-82f6-11da31d68e7d` | `THINO COFFEE` | `192.168.1.144` |

Mỗi lần boot đều đạt:

- SSH strict qua `pi5.local` với host key alias repo (không tự accept key, không bỏ kiểm host).
- Wi-Fi `THINO COFFEE` kết nối lại và giữ cùng IPv4 `192.168.1.144`.
- Bốn service active: `alsa-mic-init.service`, `audio-service.service`, `mosquitto.service`, `ssh.service`.
- `audio-service.service` có `NRestarts=0`.
- Mic Boost 10 dB.
- Capture 16 kHz mono PCM16.
- SoX dùng profile động 16 kHz mono và `noisered 0.20`.

Ở lần boot cuối cùng, kiểm tra thêm:

- `/etc/asound.conf` khớp với file nguồn trong repo (so sánh sha256).
- `MIC_GAIN=1.1`.
- Denoise đang bật (`ENABLE_NOISE_REDUCTION=True`).

### Ví dụ SSH từ Windows

Dùng host key alias `robot-pi5` và known_hosts riêng của repo, không dùng key global `pi5.local` (key này khác và không được xóa hoặc bypass):

```powershell
ssh -4 -o HostKeyAlias=robot-pi5 -o UserKnownHostsFile=D:/robot_service/.ssh_known_hosts -o StrictHostKeyChecking=yes pi5@pi5.local
```

### Giới hạn của bằng chứng

- mDNS chỉ giải quyết IP thay đổi trong cùng miền multicast/LAN; không đảm bảo hoạt động khi Pi và máy client khác mạng.
- Chưa kiểm chứng khi Wi-Fi hoặc IP thay đổi sang mạng khác; Wi-Fi mới cần credentials, và SSH xuyên mạng cần VPN/tunnel riêng.
- Chưa soak nhiều ngày; ba lần reboot chỉ chứng minh phục hồi sau reboot, không hứa uptime tuyệt đối.
- Key global `pi5.local` trong `~/.ssh/known_hosts` khác key repo; không xóa và không bypass, chỉ dùng alias + known_hosts repo cho kết nối đã xác minh.

