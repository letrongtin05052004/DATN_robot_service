# REQUEST - Ổn định micro lâu dài

- Người dùng muốn cấu hình lọc nhiễu vừa kiểm chứng trên Pi `pi5@192.168.1.144` giữ nguyên qua restart/reboot và tự phục hồi khi lỗi đọc mic tái phát. Dùng 9router/DeepSeek backend; không hứa 100% hết nhiễu khi nguyên nhân PCM thô chưa bắt được.
- Hiện service active, `NRestarts=0`, profile mới 16 kHz mono được tạo; `/etc/asound.conf` khớp repo, Mic Boost 10 dB, `MIC_GAIN=1.1`, SoX 0.20. ALSA và init service còn hardcode `card 2`; card symbolic `sndrpigooglevoi` được `amixer` chấp nhận. `record_phrase` hiện lặp vô hạn khi stream.read liên tiếp lỗi; worker ban đầu open thất bại thì dừng thread dù process/service vẫn active.
- Giữ luồng VAD, guard bão hòa, gain, SoX và thay đổi khác của người dùng. Chỉ sửa rủi ro cấu hình/khả năng phục hồi có bằng chứng; có regression và backup trước deploy. Quan sát service sau restart, không ghi đè WAV mẫu.
