import 'package:flutter/material.dart';
import '../adam/adam_face.dart';
import '../adam/adam_face_engine.dart';
import '../services/robot_socket_service.dart';
import '../widgets/logo_iuh_widget.dart';
import '../widgets/subtitle_widget.dart';
import '../widgets/connection_badge.dart';
import '../widgets/battery_indicator.dart';

/// Màn hình chính đại diện cho Robot ADAM trên Android Tablet.
/// Hoạt động ở chế độ Toàn màn hình (Immersive Sticky Mode), Xoay ngang (Landscape), Nền tối đen huyền tuyệt đối.
/// Tích hợp giao tiếp WebSocket thời gian thực với AI Backend qua USB Tethering / Wi-Fi.
class AdamScreen extends StatefulWidget {
  final AdamFaceEngine engine;
  final RobotSocketService? socketService;

  const AdamScreen({super.key, required this.engine, this.socketService});

  @override
  State<AdamScreen> createState() => _AdamScreenState();
}

class _AdamScreenState extends State<AdamScreen> {
  late final RobotSocketService _socketService;
  late final bool _ownsSocketService;

  @override
  void initState() {
    super.initState();
    if (widget.socketService != null) {
      _socketService = widget.socketService!;
      _ownsSocketService = false;
    } else {
      _socketService = RobotSocketService(engine: widget.engine);
      _ownsSocketService = true;
    }
    _socketService.connect();
  }

  @override
  void dispose() {
    if (_ownsSocketService) {
      _socketService.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MediaQuery.removePadding(
      context: context,
      removeTop: true,
      removeBottom: true,
      removeLeft: true,
      removeRight: true,
      child: Scaffold(
        resizeToAvoidBottomInset: false,
        backgroundColor: const Color(0xFF000000),
        body: Stack(
          fit: StackFit.expand,
          children: [
            // 1. Vector Renderer ADAM Face Engine + Chạm để đánh thức / ngắt lời
            GestureDetector(
              behavior: HitTestBehavior.opaque,
              onTap: () {
                if (widget.engine.isSpeaking ||
                    _socketService.activeSpeakingIds.isNotEmpty) {
                  debugPrint(
                    '[AdamScreen] Chạm vào màn hình khi Robot đang nói -> Gửi StopSpeaking!',
                  );
                  _socketService.sendStopSpeaking();
                } else {
                  debugPrint(
                    '[AdamScreen] Chạm vào màn hình Robot -> Gửi WakeUp!',
                  );
                  _socketService.sendWakeUp();
                }
              },
              child: AdamFace(engine: widget.engine),
            ),

            // 2. Official IUH Logo (Industrial University of Ho Chi Minh City)
            const LogoIuhWidget(top: 35, left: 35, height: 60),

            // 3. Phụ đề chữ Neon Cyberpunk dưới cằm Robot
            Positioned(
              bottom: 28,
              left: 0,
              right: 0,
              child: IgnorePointer(
                ignoring: true,
                child: SubtitleWidget(
                  subtitleNotifier: _socketService.subtitleNotifier,
                ),
              ),
            ),

            // 4. Badge kết nối WebSocket + Cụm hiển thị pin kiểu iPad & Pill cảnh báo pin yếu
            Positioned(
              top: 35,
              right: 35,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      ConnectionBadge(socketService: _socketService),
                      const SizedBox(width: 12),
                      BatteryIndicator(socketService: _socketService),
                    ],
                  ),
                  const SizedBox(height: 6),
                  BatteryWarningPill(socketService: _socketService),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
