import 'package:flutter/material.dart';
import '../services/robot_socket_service.dart';

/// Badge hiển thị trạng thái kết nối WebSocket thời gian thực ở góc màn hình.
/// Cho phép bấm vào để mở Dialog cấu hình nhanh địa chỉ IP USB Tethering.
class ConnectionBadge extends StatelessWidget {
  final RobotSocketService socketService;

  const ConnectionBadge({super.key, required this.socketService});

  void _showConfigDialog(BuildContext context) {
    final textController = TextEditingController(text: socketService.serverUrl);

    showDialog(
      context: context,
      builder: (dialogCtx) {
        return AlertDialog(
          backgroundColor: const Color(0xFF0F172A),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(20),
            side: const BorderSide(color: Color(0xFF00E5FF), width: 1.5),
          ),
          title: const Row(
            children: [
              Icon(
                Icons.settings_ethernet_rounded,
                color: Color(0xFF00E5FF),
                size: 24,
              ),
              SizedBox(width: 10),
              Text(
                'Cấu hình IP AI ADAM',
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 18,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ],
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Nhập địa chỉ WebSocket Server (PC / Raspberry Pi 5):',
                  style: TextStyle(color: Color(0xFF94A3B8), fontSize: 13),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: textController,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 15,
                    fontFamily: 'monospace',
                  ),
                  decoration: InputDecoration(
                    hintText: 'ws://192.168.42.129:8765',
                    hintStyle: const TextStyle(color: Colors.white38),
                    filled: true,
                    fillColor: const Color(0xFF1E293B),
                    contentPadding: const EdgeInsets.symmetric(
                      horizontal: 14,
                      vertical: 12,
                    ),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                      borderSide: const BorderSide(color: Color(0xFF334155)),
                    ),
                    focusedBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                      borderSide: const BorderSide(
                        color: Color(0xFF00E5FF),
                        width: 1.5,
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 14),
                ValueListenableBuilder<List<String>>(
                  valueListenable: socketService.ipHistoryStore.recentAddresses,
                  builder: (context, history, _) {
                    if (history.isEmpty) return const SizedBox.shrink();
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Kết nối gần đây:',
                          style: TextStyle(
                            color: Color(0xFF94A3B8),
                            fontSize: 12,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 8,
                          runSpacing: 6,
                          children: history.map((ipPort) {
                            return InputChip(
                              backgroundColor: const Color(0xFF1E293B),
                              side: const BorderSide(color: Color(0xFF00E5FF), width: 0.8),
                              avatar: const Icon(
                                Icons.history_rounded,
                                size: 15,
                                color: Color(0xFF00E5FF),
                              ),
                              label: Text(
                                ipPort,
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 11.5,
                                  fontFamily: 'monospace',
                                ),
                              ),
                              deleteIcon: const Icon(
                                Icons.close_rounded,
                                size: 14,
                                color: Colors.white54,
                              ),
                              onPressed: () {
                                textController.text = 'ws://$ipPort';
                              },
                              onDeleted: () {
                                socketService.ipHistoryStore.remove(ipPort);
                              },
                            );
                          }).toList(),
                        ),
                        const SizedBox(height: 14),
                      ],
                    );
                  },
                ),
                const Text(
                  'Địa chỉ nhanh phổ biến:',
                  style: TextStyle(
                    color: Color(0xFF64748B),
                    fontSize: 12,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: [
                    _presetChip(
                      textController,
                      '192.168.42.238:8765',
                      'USB Laptop',
                    ),
                    _presetChip(
                      textController,
                      '192.168.60.226:8765',
                      'Wi-Fi Laptop',
                    ),
                    _presetChip(
                      textController,
                      '192.168.42.129:8765',
                      'USB Gateway',
                    ),
                    _presetChip(
                      textController,
                      '127.0.0.1:8765',
                      'ADB Reverse',
                    ),
                  ],
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(dialogCtx).pop(),
              child: const Text(
                'Đóng',
                style: TextStyle(color: Colors.white60),
              ),
            ),
            ElevatedButton(
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF00E5FF),
                foregroundColor: Colors.black,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                ),
                padding: const EdgeInsets.symmetric(
                  horizontal: 16,
                  vertical: 10,
                ),
              ),
              onPressed: () {
                final input = textController.text.trim();
                if (input.isNotEmpty) {
                  socketService.updateServerAddress(input);
                }
                Navigator.of(dialogCtx).pop();
              },
              child: const Text(
                'Kết nối ngay',
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
            ),
          ],
        );
      },
    );
  }

  Widget _presetChip(
    TextEditingController controller,
    String ipPort,
    String label,
  ) {
    return ActionChip(
      backgroundColor: const Color(0xFF1E293B),
      side: const BorderSide(color: Color(0xFF334155)),
      label: Text(
        '$ipPort ($label)',
        style: const TextStyle(color: Color(0xFF38BDF8), fontSize: 11),
      ),
      onPressed: () {
        controller.text = 'ws://$ipPort';
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<bool>(
      valueListenable: socketService.isConnected,
      builder: (context, connected, child) {
        final dotColor = connected
            ? const Color(0xFF00E676)
            : const Color(0xFFFF5252);
        final statusText = connected ? 'AI ADAM Online' : 'Mất kết nối';

        return Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: () => _showConfigDialog(context),
            borderRadius: BorderRadius.circular(20),
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              decoration: BoxDecoration(
                color: Colors.black.withValues(alpha: 0.7),
                borderRadius: BorderRadius.circular(20),
                border: Border.all(
                  color: dotColor.withValues(alpha: 0.5),
                  width: 1,
                ),
                boxShadow: [
                  BoxShadow(
                    color: dotColor.withValues(alpha: 0.2),
                    blurRadius: 10,
                  ),
                ],
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    width: 9,
                    height: 9,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: dotColor,
                      boxShadow: [
                        BoxShadow(
                          color: dotColor,
                          blurRadius: 6,
                          spreadRadius: 1,
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  Text(
                    statusText,
                    style: TextStyle(
                      color: dotColor,
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      letterSpacing: 0.3,
                    ),
                  ),
                  const SizedBox(width: 4),
                  const Icon(
                    Icons.settings_outlined,
                    color: Colors.white54,
                    size: 14,
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}
