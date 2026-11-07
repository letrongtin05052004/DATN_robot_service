# Đính chính oracle của Codex, không sửa app để chiều test

DeepSeek114focused1FAIL155PASS5.04s. Failure duy nhất test mixedstring expected listeneralternatives giữrawstr. Source `analyze_stt_result`789–799 từtrướcvòng113 đã chuẩn hóa str thành `{transcript:...}`. Oracle củaCodex sai kiểu dữliệu; khôngphảilỗi app114. Đã sửaassert theo contract hiệncó, vẫn yêu cầu conflictSensor được giữ, khôngappendAzurePLC, danh sáchnguồnkhôngmutate. Khônghạ ràngbuộcsemantic/security, khôngskip/xfail. Cácpositivecallback/transport/backendoralyes đềuPASS ở114. Chạyđộc lập lại trướcfull.
