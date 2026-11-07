import 'package:flutter/material.dart';
import 'adam_face_engine.dart';
import 'painters/adam_face_painter.dart';

/// Widget đại diện cho Khuôn mặt Robot ADAM.
/// Tự động quản lý vòng đời AnimationController (60 FPS loop) và render qua CustomPainter.
class AdamFace extends StatefulWidget {
  final AdamFaceEngine engine;

  const AdamFace({super.key, required this.engine});

  @override
  State<AdamFace> createState() => _AdamFaceState();
}

class _AdamFaceState extends State<AdamFace>
    with SingleTickerProviderStateMixin {
  late final AnimationController _animController;

  @override
  void initState() {
    super.initState();
    // Vòng lặp animation mượt mà 60 FPS (3 giây mỗi chu kỳ)
    _animController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 3),
    )..repeat();

    _animController.addListener(_onFrameUpdate);
  }

  void _onFrameUpdate() {
    final RenderBox? renderBox = context.findRenderObject() as RenderBox?;
    if (renderBox != null && renderBox.hasSize) {
      widget.engine.updateFrameMetrics(_animController.value, renderBox.size);
    }
  }

  @override
  void dispose() {
    _animController.removeListener(_onFrameUpdate);
    _animController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final currentSize = Size(constraints.maxWidth, constraints.maxHeight);
        return ListenableBuilder(
          listenable: Listenable.merge([widget.engine, _animController]),
          builder: (context, child) {
            return CustomPaint(
              size: currentSize,
              painter: AdamFacePainter(
                pose: widget.engine.currentFacePose,
                emotion: widget.engine.currentEmotion,
                previousEmotion: widget.engine.previousEmotion,
                transitionProgress: widget.engine.transitionProgress,
                isBlinking: widget.engine.isBlinking,
                isSpeaking: widget.engine.isSpeaking,
                mouthOpenness: widget.engine.mouthOpenness,
                gazeX: widget.engine.gazeX,
                gazeY: widget.engine.gazeY,
                isTrackingFace: widget.engine.isTrackingFace,
                animationValue: _animController.value,
              ),
            );
          },
        );
      },
    );
  }
}
