import 'package:flutter/material.dart';
import '../adam/adam_emotion.dart';
import '../adam/adam_face_engine.dart';

/// Controller tương thích ngược với codebase cũ, ủy quyền cho AdamFaceEngine
class AdamEmotionController extends ChangeNotifier {
  final AdamFaceEngine engine;

  AdamEmotionController({AdamFaceEngine? faceEngine})
    : engine = faceEngine ?? AdamFaceEngine() {
    engine.addListener(notifyListeners);
  }

  @override
  void dispose() {
    engine.removeListener(notifyListeners);
    super.dispose();
  }

  AdamEmotion get currentEmotion => engine.currentEmotion;
  bool get isBlinking => engine.isBlinking;
  bool get isSpeaking => engine.isSpeaking;

  void setEmotion(AdamEmotion emotion) => engine.setEmotionEnum(emotion);
  void triggerBlink() => engine.triggerBlink();
  void setSpeaking(bool speaking) => engine.setSpeaking(speaking);
  void toggleSpeaking() => engine.toggleSpeaking();
  void playAnimation(String animationId) => engine.playAnimation(animationId);
}
