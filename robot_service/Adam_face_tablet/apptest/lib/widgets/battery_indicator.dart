import 'dart:async';
import 'package:flutter/material.dart';
import '../models/battery_status.dart';
import '../services/robot_socket_service.dart';

/// Cụm hiển thị pin kiểu iPadOS cho góc trên phải màn hình Tablet ADAM.
///
/// - Hiển thị `%` + icon pin bo tròn có núm cực phải (30×14 px), tia sét xanh khi đang sạc.
/// - Hiển thị pill cảnh báo `"Pin yếu"` (vàng, warning=1) hoặc `"Pin rất yếu · cần sạc"` (đỏ, warning=2)
///   bên dưới cụm góc phải; tự ẩn khi đang sạc hoặc mất tín hiệu.
/// - Không bao giờ hiển thị `0%` thay cho `null`/`stale`/`unknown` (hiển thị `--`).
/// - Chạm vào cụm pin mở thẻ chi tiết tự ẩn sau 4 giây, không lan sự kiện xuống nền `sendWakeUp`.
class BatteryIndicator extends StatefulWidget {
  final RobotSocketService socketService;

  const BatteryIndicator({super.key, required this.socketService});

  @override
  State<BatteryIndicator> createState() => _BatteryIndicatorState();
}

class _BatteryIndicatorState extends State<BatteryIndicator>
    with SingleTickerProviderStateMixin {
  late final AnimationController _pulseController;
  bool _showPopover = false;
  Timer? _popoverTimer;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 2),
    );
    widget.socketService.batteryNotifier.addListener(_onBatteryChanged);
    _syncPulse(widget.socketService.batteryNotifier.value);
  }

  @override
  void dispose() {
    widget.socketService.batteryNotifier.removeListener(_onBatteryChanged);
    _popoverTimer?.cancel();
    _pulseController.dispose();
    super.dispose();
  }

  void _onBatteryChanged() {
    if (mounted) {
      _syncPulse(widget.socketService.batteryNotifier.value);
    }
  }

  void _syncPulse(BatteryStatus bat) {
    final shouldPulse = bat.isOk && !bat.isCharging && bat.warning == 2;
    if (shouldPulse) {
      if (!_pulseController.isAnimating) {
        _pulseController.repeat(reverse: true);
      }
    } else {
      if (_pulseController.isAnimating) {
        _pulseController.stop();
        _pulseController.value = 0.0;
      }
    }
  }

  void _togglePopover() {
    _popoverTimer?.cancel();
    setState(() {
      _showPopover = !_showPopover;
    });
    if (_showPopover) {
      _popoverTimer = Timer(const Duration(seconds: 4), () {
        if (mounted) {
          setState(() => _showPopover = false);
        }
      });
    }
  }

  String _formatVoltage(double? v) {
    if (v == null || !v.isFinite) return '— V';
    return '${v.toStringAsFixed(2).replaceAll('.', ',')} V';
  }

  String _describeState(BatteryStatus bat) {
    if (!bat.isOk) {
      return bat.status == 'stale'
          ? 'Mất tín hiệu quá 5 s (stale)'
          : 'Chưa có dữ liệu pin';
    }
    final agePart = bat.ageMs != null
        ? ' · cập nhật ${(bat.ageMs! / 1000.0).toStringAsFixed(1).replaceAll('.', ',')} s trước'
        : '';
    if (bat.isCharging) {
      final basis = bat.chargingBasis != null ? ' · ${bat.chargingBasis}' : '';
      return 'Đang sạc (ước tính từ điện áp$basis)$agePart';
    }
    switch (bat.percentState) {
      case 'held':
        return 'Đang giữ (robot di chuyển)$agePart';
      case 'settling':
        return 'Đang chờ ổn định để chốt %$agePart';
      case 'live':
        return 'Đang đo nghỉ$agePart';
      default:
        return 'Không xác định$agePart';
    }
  }

  String _describeCharging(BatteryStatus bat) {
    if (!bat.isOk) return 'Không hiển thị giả 0%';
    if (bat.isCharging) {
      return bat.chargingSource == 'heuristic'
          ? 'Sạc: ước tính từ điện áp (không có cảm biến sạc)'
          : 'Sạc: đang cắm (${bat.chargingSource})';
    }
    if (bat.charging == false) return 'Sạc: không phát hiện';
    return 'Sạc: không xác định';
  }

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<BatteryStatus>(
      valueListenable: widget.socketService.batteryNotifier,
      builder: (context, bat, _) {

        final String labelText;
        final Color textColor;
        final Color borderColor;
        final Color fillColor;
        final double fillFraction;

        if (!bat.isOk) {
          labelText = '--';
          textColor = const Color(0xFF94A3B8).withValues(alpha: 0.8);
          borderColor = const Color(0xFF94A3B8).withValues(alpha: 0.6);
          fillColor = Colors.transparent;
          fillFraction = 0.0;
        } else if (bat.isSettling || bat.percent == null) {
          labelText = '…';
          textColor = Colors.white.withValues(alpha: 0.85);
          borderColor = Colors.white.withValues(alpha: 0.75);
          fillColor = Colors.transparent;
          fillFraction = 0.0;
        } else {
          final p = bat.percent!.clamp(0, 100);
          labelText = '$p%';
          textColor = Colors.white.withValues(alpha: 0.9);
          borderColor = Colors.white.withValues(alpha: 0.85);
          fillFraction = p / 100.0;
          if (bat.isCharging) {
            fillColor = const Color(0xFF30D158); // iPadOS green
          } else if (bat.warning == 2) {
            fillColor = const Color(0xFFFF453A); // iPadOS red
          } else if (bat.warning == 1) {
            fillColor = const Color(0xFFFFD60A); // iPadOS amber
          } else {
            fillColor = Colors.white;
          }
        }

        final iconWidget = _BatteryGlyph(
          borderColor: borderColor,
          fillColor: fillColor,
          fillFraction: fillFraction,
          showBolt: bat.isCharging,
        );

        final animatedIcon = AnimatedBuilder(
          animation: _pulseController,
          builder: (context, child) {
            final opacity = (bat.isOk && !bat.isCharging && bat.warning == 2)
                ? (1.0 - 0.65 * _pulseController.value)
                : 1.0;
            return Opacity(opacity: opacity, child: child);
          },
          child: iconWidget,
        );

        return Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            GestureDetector(
              behavior: HitTestBehavior.opaque,
              onTap: _togglePopover,
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      labelText,
                      key: const Key('batteryPercentText'),
                      style: TextStyle(
                        color: textColor,
                        fontSize: 16,
                        fontWeight: FontWeight.w600,
                        letterSpacing: -0.2,
                        fontFeatures: const [FontFeature.tabularFigures()],
                      ),
                    ),
                    const SizedBox(width: 6),
                    animatedIcon,
                  ],
                ),
              ),
            ),
            if (_showPopover)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: () {
                    _popoverTimer?.cancel();
                    setState(() => _showPopover = false);
                  },
                  child: Container(
                    key: const Key('batteryPopover'),
                    constraints: const BoxConstraints(maxWidth: 280),
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                    decoration: BoxDecoration(
                      color: const Color(0xFF0F172A).withValues(alpha: 0.94),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(
                        color: Colors.white.withValues(alpha: 0.18),
                        width: 1,
                      ),
                    ),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(
                          bat.isOk
                              ? '${_formatVoltage(bat.voltageV)} · ${bat.percent != null ? "${bat.percent}%" : "đang ổn định"}'
                              : 'Không có dữ liệu pin',
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 12.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          _describeState(bat),
                          textAlign: TextAlign.right,
                          style: const TextStyle(
                            color: Color(0xFFCBD5E1),
                            fontSize: 11,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          _describeCharging(bat),
                          textAlign: TextAlign.right,
                          style: const TextStyle(
                            color: Color(0xFF94A3B8),
                            fontSize: 10.5,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}

/// Pill cảnh báo pin yếu (`warning == 1` hoặc `2`) đặt 6 px bên dưới hàng góc trên phải.
class BatteryWarningPill extends StatelessWidget {
  final RobotSocketService socketService;

  const BatteryWarningPill({super.key, required this.socketService});

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<BatteryStatus>(
      valueListenable: socketService.batteryNotifier,
      builder: (context, bat, _) {
        final visible = bat.shouldShowWarningPill;
        final isCritical = bat.warning == 2;
        final color = isCritical
            ? const Color(0xFFFF6B6B)
            : const Color(0xFFFFD60A);
        final borderColor = isCritical
            ? const Color(0xFFFF453A).withValues(alpha: 0.78)
            : const Color(0xFFFFD60A).withValues(alpha: 0.68);
        final text = isCritical ? 'Pin rất yếu · cần sạc' : 'Pin yếu';

        return IgnorePointer(
          ignoring: true,
          child: AnimatedOpacity(
            duration: const Duration(milliseconds: 300),
            opacity: visible ? 1.0 : 0.0,
            child: visible
                ? Container(
                    key: const Key('batteryWarningPill'),
                    height: 22,
                    padding: const EdgeInsets.symmetric(horizontal: 10),
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      color: Colors.black.withValues(alpha: 0.35),
                      borderRadius: BorderRadius.circular(11),
                      border: Border.all(color: borderColor, width: 1),
                    ),
                    child: Text(
                      text,
                      style: TextStyle(
                        color: color,
                        fontSize: 13,
                        fontWeight: FontWeight.w500,
                        height: 1.0,
                      ),
                    ),
                  )
                : const SizedBox.shrink(),
          ),
        );
      },
    );
  }
}

class _BatteryGlyph extends StatelessWidget {
  final Color borderColor;
  final Color fillColor;
  final double fillFraction;
  final bool showBolt;

  const _BatteryGlyph({
    required this.borderColor,
    required this.fillColor,
    required this.fillFraction,
    required this.showBolt,
  });

  @override
  Widget build(BuildContext context) {
    const double bodyWidth = 30.0;
    const double bodyHeight = 14.0;
    const double innerMaxWidth = bodyWidth - 6.0; // border 1.5*2 + pad 1.5*2
    final double fillWidth = fillFraction > 0
        ? (innerMaxWidth * fillFraction).clamp(2.0, innerMaxWidth)
        : 0.0;

    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        SizedBox(
          width: bodyWidth,
          height: bodyHeight,
          child: Stack(
            alignment: Alignment.center,
            clipBehavior: Clip.none,
            children: [
              Container(
                width: bodyWidth,
                height: bodyHeight,
                padding: const EdgeInsets.all(1.5),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(4),
                  border: Border.all(color: borderColor, width: 1.5),
                ),
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: fillWidth > 0
                      ? AnimatedContainer(
                          duration: const Duration(milliseconds: 300),
                          width: fillWidth,
                          height: double.infinity,
                          decoration: BoxDecoration(
                            color: fillColor,
                            borderRadius: BorderRadius.circular(2),
                          ),
                        )
                      : const SizedBox.shrink(),
                ),
              ),
              if (showBolt)
                const CustomPaint(
                  key: Key('batteryChargingBolt'),
                  size: Size(8.0, 11.0),
                  painter: _ChargingBoltPainter(),
                ),
            ],
          ),
        ),
        Container(
          width: 2.5,
          height: 5.5,
          margin: const EdgeInsets.only(left: 1.5),
          decoration: BoxDecoration(
            color: borderColor.withValues(alpha: 0.85),
            borderRadius: const BorderRadius.only(
              topRight: Radius.circular(1.5),
              bottomRight: Radius.circular(1.5),
            ),
          ),
        ),
      ],
    );
  }
}


/// Vẽ tia sét vector căn giữa tuyệt đối theo hình học (không lệch baseline như icon font).
class _ChargingBoltPainter extends CustomPainter {
  const _ChargingBoltPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;
    final path = Path()
      ..moveTo(w * 0.62, 0.0)
      ..lineTo(w * 0.08, h * 0.56)
      ..lineTo(w * 0.46, h * 0.56)
      ..lineTo(w * 0.38, h)
      ..lineTo(w * 0.92, h * 0.44)
      ..lineTo(w * 0.54, h * 0.44)
      ..close();

    final outlinePaint = Paint()
      ..color = Colors.black.withValues(alpha: 0.45)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.1
      ..strokeJoin = StrokeJoin.round;
    canvas.drawPath(path, outlinePaint);

    final fillPaint = Paint()
      ..color = Colors.white
      ..style = PaintingStyle.fill;
    canvas.drawPath(path, fillPaint);
  }

  @override
  bool shouldRepaint(covariant _ChargingBoltPainter oldDelegate) => false;
}
