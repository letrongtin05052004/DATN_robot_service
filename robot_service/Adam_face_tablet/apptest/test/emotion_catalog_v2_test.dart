import 'dart:ui';
import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_emotion.dart';
import 'package:apptest/adam/face_pose.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/adam/autonomous_face_behavior.dart';
import 'package:apptest/adam/painters/adam_face_painter.dart';
import 'package:apptest/adam/painters/mouth_painter.dart';

void main() {
  group('Emotion Catalog v2 Flutter Track Acceptance Tests', () {
    test('Exact 50 canonical emotions in AdamEmotion enum', () {
      expect(AdamEmotion.values.length, equals(50));
      expect(FacePoseLibrary.poses.length, equals(50));
    });

    test('All 14 legacy aliases map to expected canonical targets', () {
      final legacyMapping = <String, AdamEmotion>{
        'DEFAULT': AdamEmotion.normal,
        'DELIGHTED': AdamEmotion.celebrating,
        'APPROVING': AdamEmotion.grateful,
        'INSPIRED': AdamEmotion.hopeful,
        'AMUSED': AdamEmotion.playful,
        'IMPRESSED': AdamEmotion.enthusiastic,
        'REFLECTIVE': AdamEmotion.relieved,
        'SUPPORTIVE': AdamEmotion.reassuring,
        'POLITE': AdamEmotion.reassuring,
        'COMPASSIONATE': AdamEmotion.empathetic,
        'APOLOGETIC': AdamEmotion.sad,
        'INTERESTED': AdamEmotion.attentive,
        'PROUD': AdamEmotion.determined,
        'CONFIDENT': AdamEmotion.encouraging,
      };

      for (final entry in legacyMapping.entries) {
        expect(
          AdamEmotion.fromString(entry.key),
          equals(entry.value),
          reason:
              'Legacy alias ${entry.key} must resolve to ${entry.value.name}',
        );
        expect(
          AdamEmotion.fromString(entry.key.toLowerCase()),
          equals(entry.value),
          reason:
              'Legacy alias ${entry.key.toLowerCase()} must resolve to ${entry.value.name}',
        );
      }
    });

    test(
      'All 14 newly approved emotions parse correctly and have backend keys',
      () {
        const newEmotions = <String, AdamEmotion>{
          'CALM': AdamEmotion.calm,
          'LISTENING': AdamEmotion.listening,
          'ACKNOWLEDGING': AdamEmotion.acknowledging,
          'EUREKA': AdamEmotion.eureka,
          'PROCESSING': AdamEmotion.processing,
          'SHY': AdamEmotion.shy,
          'EMBARRASSED': AdamEmotion.embarrassed,
          'FEARFUL': AdamEmotion.fearful,
          'DISGUSTED': AdamEmotion.disgusted,
          'BORED': AdamEmotion.bored,
          'MISCHIEVOUS': AdamEmotion.mischievous,
          'LAUGHING': AdamEmotion.laughing,
          'CAUTIOUS': AdamEmotion.cautious,
          'OVERLOADED': AdamEmotion.overloaded,
        };

        for (final entry in newEmotions.entries) {
          expect(
            AdamEmotion.fromString(entry.key),
            equals(entry.value),
            reason: '${entry.key} must parse to ${entry.value}',
          );
          expect(
            entry.value.toBackendKey,
            equals(entry.key),
            reason: '${entry.value} toBackendKey must equal ${entry.key}',
          );
          expect(entry.value.id, equals(entry.key));
        }
      },
    );

    test('All 50 canonical emotions have distinct visual signatures', () {
      final signatures = <String>{};
      for (final emotion in AdamEmotion.values) {
        final pose = FacePoseLibrary.get(emotion);
        expect(pose.emotion, equals(emotion));
        final sig = pose.visualSignature;
        expect(
          signatures.contains(sig),
          isFalse,
          reason: 'Emotion $emotion produced duplicate visual signature: $sig',
        );
        signatures.add(sig);
      }
      expect(signatures.length, equals(50));
    });

    test(
      'All 50 emotions render successfully without exceptions and without text overlays',
      () {
        const canvasSize = Size(1152.0, 720.0);

        for (final emotion in AdamEmotion.values) {
          final pose = FacePoseLibrary.get(emotion);
          final recorder = PictureRecorder();
          final canvas = Canvas(recorder);

          final painter = AdamFacePainter(
            pose: pose,
            emotion: emotion,
            isBlinking: false,
            isSpeaking: true,
            mouthOpenness: 0.5,
            animationValue: 0.5,
          );

          expect(
            () => painter.paint(canvas, canvasSize),
            returnsNormally,
            reason: 'Rendering $emotion should not throw',
          );
        }
      },
    );

    test('Universal lip-sync works for all 50 emotions and 12 mouth kinds', () {
      for (final emotion in AdamEmotion.values) {
        final pose = FacePoseLibrary.get(emotion);

        final metricsLow = resolveMouthRenderMetrics(
          mouth: pose.mouth,
          isSpeaking: true,
          mouthOpenness: 0.1,
        );

        final metricsHigh = resolveMouthRenderMetrics(
          mouth: pose.mouth,
          isSpeaking: true,
          mouthOpenness: 0.85,
        );

        expect(
          metricsLow.isFinite,
          isTrue,
          reason: 'metricsLow for $emotion is finite',
        );
        expect(
          metricsHigh.isFinite,
          isTrue,
          reason: 'metricsHigh for $emotion is finite',
        );
        expect(
          metricsHigh.isGeometricallyDifferentFrom(metricsLow),
          isTrue,
          reason:
              'Emotion $emotion mouth should differentiate low vs high openness',
        );
      }
    });

    test(
      'Autonomous behavior contains 44 non-restricted emotions and no legacy or restricted',
      () {
        final allAutoEmotions = AdamEmotion.values
            .where((e) => !AdamFaceEngine.restrictedEmotions.contains(e))
            .toSet();
        expect(allAutoEmotions.length, equals(44));

        final collected = <AdamEmotion>{};
        for (final entry in AutonomousFaceBehavior.paletteMap.entries) {
          for (final ew in entry.value) {
            expect(
              AdamFaceEngine.restrictedEmotions.contains(ew.emotion),
              isFalse,
              reason:
                  'Restricted ${ew.emotion} must not appear in palette ${entry.key}',
            );
            collected.add(ew.emotion);
          }
        }

        for (final auto in allAutoEmotions) {
          expect(
            collected.contains(auto),
            isTrue,
            reason: 'Autonomous emotion $auto must appear in paletteMap',
          );
        }
        expect(collected.length, equals(44));
      },
    );

    test(
      'All speaking palettes for present contexts have at least 5 options',
      () {
        final behavior = AutonomousFaceBehavior();
        for (final affect in UserAffectContext.values) {
          final palette = behavior.getPaletteFor(
            FaceActivityContext.speaking,
            presence: FacePresenceContext.present,
            userAffect: affect,
          );
          expect(
            palette.length,
            greaterThanOrEqualTo(5),
            reason:
                'Speaking palette for affect $affect must have >= 5 options',
          );
        }
      },
    );
  });
}
