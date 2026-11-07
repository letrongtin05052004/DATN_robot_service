# Rà soát độc lập (chỉ đọc)

Subagent khả dụng `review_avoidance` đã đọc source và dữ liệu lưu; không sửa file hay chạy robot, không gọi Claude/DeepSeek qua9Router.

1. Gate passing cũ chiếu vận tốc người theo yaw ADAM rồi loại khi abs(lateral_velocity)>.18. Chính cú né làm mất preference: với người.30m/s, lệch hướng≈37° đã vượtngưỡng. Dữ liệu validation01/opposing t25084.5 (d3.32m,lat−.239m/s) và opposing16 t25239.2(d3.13m,lat−.263m/s) thể hiệnđúnggate này; opposing15PASSkhôngcótrongd2–4m. Đây làbug cóevidence, khôngphảibằngchứngduynhấtmọilỗi.
2. Khi chuyển gate sangcorridorframe, vẫn cần coarseegoHeading·axis>0 để không coi người cùngchiềuphíasau làđốidiện và kéo robotquayngược. Candidateđãthêmngưỡng>.05; testngườitheosau và4odomrotations×4egoturns.
3. Giữpreference đếnkhi thân qua nhau, khôngchỉtâmqua nhau. Candidate dùng projectedrectangleextent theoegoyaw +personradius+.03 để mởrearwindow;khôngtuyênbố-.6cốđịnhđủkhirobotxoay.
4. Thửlane.8/.75/.7 trêncùngphíatrướckhibăngquangười. Khônglatchcandidatekhôngcólốitrống; matchedđổi trụcvậnđộngsẽghiđècommitthayvìđểduplicate.

Chỉ build/unitPASS khôngđồngnghĩanéđộngđạt. Phải đối chiếu controlledrepeat, human/staticclearance, contact, speed vàHome dưới cấu hìnhđãload. Các physicalcritic/footprint/velocitysafety khôngđượcgiảmđểtạoPASS.
