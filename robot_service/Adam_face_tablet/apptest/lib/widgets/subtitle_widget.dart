import 'dart:async';
import 'package:flutter/material.dart';
import '../services/robot_socket_service.dart';

/// Widget hiển thị Phụ đề thời gian thực dưới cằm Robot ADAM
/// Thiết kế phong cách Cyberpunk với hiệu ứng ánh sáng Neon phát quang (Cyan #00F3FF / Orange #FFA500).
class SubtitleWidget extends StatefulWidget {
  final ValueNotifier<SubtitleEvent?> subtitleNotifier;

  const SubtitleWidget({super.key, required this.subtitleNotifier});

  @override
  State<SubtitleWidget> createState() => SubtitleWidgetState();
}

class SubtitleWidgetState extends State<SubtitleWidget> {
  String _displayedText = RobotSocketService.defaultWaitingText;
  Color _currentColor = RobotSocketService.defaultWaitingColor;
  bool _isTyping = false;
  bool _cursorVisible = true;
  Timer? _cursorTimer;

  @override
  void initState() {
    super.initState();
    final initialEvent = widget.subtitleNotifier.value;
    if (initialEvent != null) {
      _applyEvent(initialEvent);
    }
    widget.subtitleNotifier.addListener(_onSubtitleChanged);
    _startCursorBlink();
  }

  @override
  void dispose() {
    widget.subtitleNotifier.removeListener(_onSubtitleChanged);
    _cursorTimer?.cancel();
    super.dispose();
  }

  void _startCursorBlink() {
    _cursorTimer?.cancel();
    _cursorTimer = Timer.periodic(const Duration(milliseconds: 500), (timer) {
      if (mounted && _isTyping) {
        setState(() {
          _cursorVisible = !_cursorVisible;
        });
      }
    });
  }

  void _applyEvent(SubtitleEvent event) {
    setState(() {
      if (event.append) {
        _displayedText += " ${event.text}";
      } else {
        _displayedText = event.text;
      }
      if (event.color != null) {
        _currentColor = event.color!;
      }
      _isTyping = event.typing;
    });
  }

  void _onSubtitleChanged() {
    final event = widget.subtitleNotifier.value;
    if (event == null) {
      reset();
      return;
    }
    _applyEvent(event);
  }

  /// Reset phụ đề về trạng thái chờ mặc định (phát quang cam #FFA500)
  void reset() {
    if (!mounted) return;
    setState(() {
      _displayedText = RobotSocketService.defaultWaitingText;
      _currentColor = RobotSocketService.defaultWaitingColor;
      _isTyping = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_displayedText.trim().isEmpty) {
      return const SizedBox.shrink();
    }

    final glowColor = _currentColor;
    final textToShow = _isTyping && _cursorVisible
        ? '$_displayedText ▌'
        : _displayedText;

    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 820),
        child: Container(
          margin: const EdgeInsets.symmetric(horizontal: 24),
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
          decoration: BoxDecoration(
            color: Colors.black.withValues(alpha: 0.65),
            borderRadius: BorderRadius.circular(20),
            border: Border.all(
              color: glowColor.withValues(alpha: 0.35),
              width: 1.2,
            ),
            boxShadow: [
              BoxShadow(
                color: glowColor.withValues(alpha: 0.15),
                blurRadius: 20,
                spreadRadius: 2,
              ),
            ],
          ),
          // ponytail: ceiling no crossfade because progressive words, upgrade only single text non-overlap surface
          child: Text(
            textToShow,
            textAlign: TextAlign.center,
            style: TextStyle(
              fontFamily: 'Roboto',
              color: _currentColor,
              fontSize: 21,
              fontWeight: FontWeight.w700,
              letterSpacing: 0.4,
              height: 1.4,
              shadows: [
                Shadow(
                  color: glowColor.withValues(alpha: 0.9),
                  blurRadius: 14,
                ),
                Shadow(
                  color: glowColor.withValues(alpha: 0.4),
                  blurRadius: 28,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
