import 'package:flutter/material.dart';

/// 50 Cảm xúc chính thức của ADAM theo Emotion Catalog v2
/// (26 cảm xúc nền tảng/học đường + 10 cảm xúc blend giữ lại + 14 cảm xúc mới đã duyệt).
enum AdamEmotion {
  normal, // ADAM FACE NORMAL.gif
  happy, // ADAM FACE HAPPY.gif
  bigSmile, // GIF ADAM BIG SMILE.gif
  sad, // ADAM FACE SAD.gif
  crying, // GIF ADAM BUON2.gif
  angry, // GIF ADAM ANGRY.gif
  superAngry, // GIF ADAM SIEU TUC GIAN.gif
  surprised, // ADAM FACE NGAC NHIEN.gif
  sleepy, // GIF ADAM BUON NGU.gif
  speechless, // GIF ADAM CAM LANG.gif
  curious, // GIF ADAM CHAM HOI.gif
  sweating, // GIF ADAM DO MO HOI.gif
  scrutinizing, // GIF ADAM DO XET.gif
  eyeRoll, // GIF ADAM DUA MAT.gif
  dizzy, // GIF ADAM HOA MAT.gif
  refusing, // GIF ADAM KO CHIU DAU.gif
  winking, // GIF ADAM NHAY MAT.gif
  thinking, // GIF ADAM THINKING.gif
  // Biểu cảm học đường
  welcoming, // Chào đón sinh viên/khách
  attentive, // Chăm chú lắng nghe
  focused, // Tập trung xử lý học thuật
  explaining, // Đang giải thích kiến thức
  encouraging, // Khích lệ người học
  empathetic, // Đồng cảm
  reassuring, // Trấn an
  celebrating, // Chúc mừng/tương tác tích cực
  // 10 Blend emotions giữ lại
  grateful,
  hopeful,
  enthusiastic,
  relieved,
  friendly,
  playful,
  puzzled,
  determined,
  skeptical,
  amazed,
  // 14 Cảm xúc mới đã duyệt ngày 2026-10-03
  calm,
  listening,
  acknowledging,
  eureka,
  processing,
  shy,
  embarrassed,
  fearful,
  disgusted,
  bored,
  mischievous,
  laughing,
  cautious,
  overloaded;

  /// Phân tích chuỗi tên biểu cảm (GIF filename, key) thành AdamEmotion.
  static AdamEmotion fromString(String key) =>
      AdamEmotionExtension.fromString(key);
}

extension AdamEmotionExtension on AdamEmotion {
  /// Tên hiển thị Tiếng Việt
  String get displayName {
    switch (this) {
      case AdamEmotion.normal:
        return 'Bình thường';
      case AdamEmotion.happy:
        return 'Vui vẻ';
      case AdamEmotion.bigSmile:
        return 'Cười lớn';
      case AdamEmotion.sad:
        return 'Buồn';
      case AdamEmotion.crying:
        return 'Khóc / Buồn thảm';
      case AdamEmotion.angry:
        return 'Tức giận';
      case AdamEmotion.superAngry:
        return 'Siêu tức giận';
      case AdamEmotion.surprised:
        return 'Ngạc nhiên';
      case AdamEmotion.sleepy:
        return 'Buồn ngủ';
      case AdamEmotion.speechless:
        return 'Câm lặng';
      case AdamEmotion.curious:
        return 'Hỏi chấm';
      case AdamEmotion.sweating:
        return 'Đổ mồ hôi';
      case AdamEmotion.scrutinizing:
        return 'Dò xét';
      case AdamEmotion.eyeRoll:
        return 'Đảo mắt';
      case AdamEmotion.dizzy:
        return 'Hoa mắt';
      case AdamEmotion.refusing:
        return 'Không chịu đâu';
      case AdamEmotion.winking:
        return 'Nháy mắt';
      case AdamEmotion.thinking:
        return 'Đang suy nghĩ';
      case AdamEmotion.welcoming:
        return 'Chào đón';
      case AdamEmotion.attentive:
        return 'Chăm chú';
      case AdamEmotion.focused:
        return 'Tập trung';
      case AdamEmotion.explaining:
        return 'Giải thích';
      case AdamEmotion.encouraging:
        return 'Khích lệ';
      case AdamEmotion.empathetic:
        return 'Đồng cảm';
      case AdamEmotion.reassuring:
        return 'Trấn an';
      case AdamEmotion.celebrating:
        return 'Chúc mừng';
      case AdamEmotion.grateful:
        return 'Biết ơn';
      case AdamEmotion.hopeful:
        return 'Hy vọng';
      case AdamEmotion.enthusiastic:
        return 'Nhiệt tình';
      case AdamEmotion.relieved:
        return 'Nhẹ nhõm';
      case AdamEmotion.friendly:
        return 'Thân thiện';
      case AdamEmotion.playful:
        return 'Hóm hỉnh';
      case AdamEmotion.puzzled:
        return 'Băn khoăn';
      case AdamEmotion.determined:
        return 'Quyết tâm';
      case AdamEmotion.skeptical:
        return 'Hoài nghi';
      case AdamEmotion.amazed:
        return 'Kinh ngạc';
      case AdamEmotion.calm:
        return 'Bình tâm';
      case AdamEmotion.listening:
        return 'Lắng nghe';
      case AdamEmotion.acknowledging:
        return 'Đã hiểu';
      case AdamEmotion.eureka:
        return 'À, ra rồi';
      case AdamEmotion.processing:
        return 'Đang xử lý';
      case AdamEmotion.shy:
        return 'E dè';
      case AdamEmotion.embarrassed:
        return 'Ngượng ngùng';
      case AdamEmotion.fearful:
        return 'Sợ hãi';
      case AdamEmotion.disgusted:
        return 'Khó chịu';
      case AdamEmotion.bored:
        return 'Chán';
      case AdamEmotion.mischievous:
        return 'Tinh nghịch';
      case AdamEmotion.laughing:
        return 'Cười lớn';
      case AdamEmotion.cautious:
        return 'Dè chừng';
      case AdamEmotion.overloaded:
        return 'Quá tải';
    }
  }

  /// Mã ID dạng String dùng cho AI API
  String get id {
    switch (this) {
      case AdamEmotion.normal:
        return 'NORMAL';
      case AdamEmotion.happy:
        return 'HAPPY';
      case AdamEmotion.bigSmile:
        return 'BIG_SMILE';
      case AdamEmotion.sad:
        return 'SAD';
      case AdamEmotion.crying:
        return 'CRYING';
      case AdamEmotion.angry:
        return 'ANGRY';
      case AdamEmotion.superAngry:
        return 'SUPER_ANGRY';
      case AdamEmotion.surprised:
        return 'SURPRISED';
      case AdamEmotion.sleepy:
        return 'SLEEPY';
      case AdamEmotion.speechless:
        return 'SPEECHLESS';
      case AdamEmotion.curious:
        return 'QUESTION';
      case AdamEmotion.sweating:
        return 'SWEATING';
      case AdamEmotion.scrutinizing:
        return 'SCRUTINIZING';
      case AdamEmotion.eyeRoll:
        return 'EYE_ROLL';
      case AdamEmotion.dizzy:
        return 'DIZZY';
      case AdamEmotion.refusing:
        return 'CANNOT_BEAR';
      case AdamEmotion.winking:
        return 'BLINK';
      case AdamEmotion.thinking:
        return 'THINKING';
      case AdamEmotion.welcoming:
        return 'WELCOMING';
      case AdamEmotion.attentive:
        return 'ATTENTIVE';
      case AdamEmotion.focused:
        return 'FOCUSED';
      case AdamEmotion.explaining:
        return 'EXPLAINING';
      case AdamEmotion.encouraging:
        return 'ENCOURAGING';
      case AdamEmotion.empathetic:
        return 'EMPATHETIC';
      case AdamEmotion.reassuring:
        return 'REASSURING';
      case AdamEmotion.celebrating:
        return 'CELEBRATING';
      case AdamEmotion.grateful:
        return 'GRATEFUL';
      case AdamEmotion.hopeful:
        return 'HOPEFUL';
      case AdamEmotion.enthusiastic:
        return 'ENTHUSIASTIC';
      case AdamEmotion.relieved:
        return 'RELIEVED';
      case AdamEmotion.friendly:
        return 'FRIENDLY';
      case AdamEmotion.playful:
        return 'PLAYFUL';
      case AdamEmotion.puzzled:
        return 'PUZZLED';
      case AdamEmotion.determined:
        return 'DETERMINED';
      case AdamEmotion.skeptical:
        return 'SKEPTICAL';
      case AdamEmotion.amazed:
        return 'AMAZED';
      case AdamEmotion.calm:
        return 'CALM';
      case AdamEmotion.listening:
        return 'LISTENING';
      case AdamEmotion.acknowledging:
        return 'ACKNOWLEDGING';
      case AdamEmotion.eureka:
        return 'EUREKA';
      case AdamEmotion.processing:
        return 'PROCESSING';
      case AdamEmotion.shy:
        return 'SHY';
      case AdamEmotion.embarrassed:
        return 'EMBARRASSED';
      case AdamEmotion.fearful:
        return 'FEARFUL';
      case AdamEmotion.disgusted:
        return 'DISGUSTED';
      case AdamEmotion.bored:
        return 'BORED';
      case AdamEmotion.mischievous:
        return 'MISCHIEVOUS';
      case AdamEmotion.laughing:
        return 'LAUGHING';
      case AdamEmotion.cautious:
        return 'CAUTIOUS';
      case AdamEmotion.overloaded:
        return 'OVERLOADED';
    }
  }

  /// Khóa canonical gửi sang AI Backend
  String get toBackendKey => id;

  /// Icon đại diện trên UI Debug
  IconData get icon {
    switch (this) {
      case AdamEmotion.normal:
        return Icons.sentiment_neutral;
      case AdamEmotion.happy:
        return Icons.sentiment_satisfied_alt;
      case AdamEmotion.bigSmile:
        return Icons.sentiment_very_satisfied;
      case AdamEmotion.sad:
        return Icons.sentiment_dissatisfied;
      case AdamEmotion.crying:
        return Icons.water_drop;
      case AdamEmotion.angry:
        return Icons.sentiment_very_dissatisfied;
      case AdamEmotion.superAngry:
        return Icons.whatshot;
      case AdamEmotion.surprised:
        return Icons.error_outline;
      case AdamEmotion.sleepy:
        return Icons.bedtime;
      case AdamEmotion.speechless:
        return Icons.do_not_disturb_on;
      case AdamEmotion.curious:
        return Icons.help_outline;
      case AdamEmotion.sweating:
        return Icons.grain;
      case AdamEmotion.scrutinizing:
        return Icons.center_focus_strong;
      case AdamEmotion.eyeRoll:
        return Icons.remove_red_eye;
      case AdamEmotion.dizzy:
        return Icons.sync;
      case AdamEmotion.refusing:
        return Icons.highlight_off;
      case AdamEmotion.winking:
        return Icons.remove_red_eye_outlined;
      case AdamEmotion.thinking:
        return Icons.psychology;
      case AdamEmotion.welcoming:
        return Icons.waving_hand;
      case AdamEmotion.attentive:
        return Icons.visibility;
      case AdamEmotion.focused:
        return Icons.center_focus_strong;
      case AdamEmotion.explaining:
        return Icons.record_voice_over;
      case AdamEmotion.encouraging:
        return Icons.thumb_up_alt;
      case AdamEmotion.empathetic:
        return Icons.favorite;
      case AdamEmotion.reassuring:
        return Icons.health_and_safety;
      case AdamEmotion.celebrating:
        return Icons.celebration;
      case AdamEmotion.grateful:
        return Icons.volunteer_activism;
      case AdamEmotion.hopeful:
        return Icons.wb_sunny;
      case AdamEmotion.enthusiastic:
        return Icons.local_fire_department;
      case AdamEmotion.relieved:
        return Icons.spa;
      case AdamEmotion.friendly:
        return Icons.handshake;
      case AdamEmotion.playful:
        return Icons.celebration;
      case AdamEmotion.puzzled:
        return Icons.quiz;
      case AdamEmotion.determined:
        return Icons.sports_score;
      case AdamEmotion.skeptical:
        return Icons.flaky;
      case AdamEmotion.amazed:
        return Icons.auto_awesome;
      case AdamEmotion.calm:
        return Icons.spa;
      case AdamEmotion.listening:
        return Icons.hearing;
      case AdamEmotion.acknowledging:
        return Icons.check_circle_outline;
      case AdamEmotion.eureka:
        return Icons.lightbulb_outline;
      case AdamEmotion.processing:
        return Icons.hourglass_top;
      case AdamEmotion.shy:
        return Icons.sentiment_neutral_outlined;
      case AdamEmotion.embarrassed:
        return Icons.close;
      case AdamEmotion.fearful:
        return Icons.warning_amber;
      case AdamEmotion.disgusted:
        return Icons.mood_bad;
      case AdamEmotion.bored:
        return Icons.remove;
      case AdamEmotion.mischievous:
        return Icons.smart_toy_outlined;
      case AdamEmotion.laughing:
        return Icons.sentiment_very_satisfied;
      case AdamEmotion.cautious:
        return Icons.shield_outlined;
      case AdamEmotion.overloaded:
        return Icons.bolt;
    }
  }

  /// Map linh hoạt từ String (tên file GIF hoặc tên emotion) sang AdamEmotion canonical.
  /// Nhận 14 legacy aliases và trả về canonical target tương ứng theo REQUEST.md.
  static AdamEmotion fromString(String key) {
    final normalized = key
        .trim()
        .toUpperCase()
        .replaceAll('.GIF', '')
        .replaceAll('GIF ADAM ', '')
        .replaceAll('ADAM FACE ', '')
        .replaceAll('ADAM ', '');

    switch (normalized) {
      // 14 Legacy Aliases -> Canonical Target
      case 'DEFAULT':
      case 'MACDINH':
      case 'NORMAL':
      case 'BINH THUONG':
      case 'BINH_THUONG':
        return AdamEmotion.normal;

      case 'DELIGHTED':
      case 'HON HO':
      case 'HON_HO':
      case 'VUI SUONG':
      case 'VUI_SUONG':
      case 'CELEBRATING':
      case 'CELEBRATE':
      case 'CHUC MUNG':
      case 'CHUC_MUNG':
        return AdamEmotion.celebrating;

      case 'APPROVING':
      case 'TAN THANH':
      case 'TAN_THANH':
      case 'GRATEFUL':
      case 'BIET ON':
      case 'BIET_ON':
      case 'CAM KICH':
      case 'CAM_KICH':
        return AdamEmotion.grateful;

      case 'INSPIRED':
      case 'TRUYEN CAM HUNG':
      case 'TRUYEN_CAM_HUNG':
      case 'HOPEFUL':
      case 'HY VONG':
      case 'HY_VONG':
        return AdamEmotion.hopeful;

      case 'AMUSED':
      case 'THICH THU':
      case 'THICH_THU':
      case 'PLAYFUL':
      case 'HOM HINH':
      case 'HOM_HINH':
      case 'DUA VUI':
      case 'DUA_VUI':
        return AdamEmotion.playful;

      case 'IMPRESSED':
      case 'AN TUONG':
      case 'AN_TUONG':
      case 'THAN PHUC':
      case 'THAN_PHUC':
      case 'ENTHUSIASTIC':
      case 'NHIET TINH':
      case 'NHIET_TINH':
      case 'NHIET HUYET':
      case 'NHIET_HUYET':
        return AdamEmotion.enthusiastic;

      case 'REFLECTIVE':
      case 'SUY NGAM':
      case 'SUY_NGAM':
      case 'CHIEM NGHIEM':
      case 'CHIEM_NGHIEM':
      case 'RELIEVED':
      case 'NHE NHOM':
      case 'NHE_NHOM':
      case 'THO PHAO':
      case 'THO_PHAO':
        return AdamEmotion.relieved;

      case 'SUPPORTIVE':
      case 'UNG HO':
      case 'UNG_HO':
      case 'HO TRO':
      case 'HO_TRO':
      case 'POLITE':
      case 'LICH SU':
      case 'LICH_SU':
      case 'REASSURING':
      case 'REASSURE':
      case 'TRAN AN':
      case 'TRAN_AN':
        return AdamEmotion.reassuring;

      case 'COMPASSIONATE':
      case 'TRAC AN':
      case 'TRAC_AN':
      case 'EMPATHETIC':
      case 'EMPATHY':
      case 'DONG CAM':
      case 'DONG_CAM':
        return AdamEmotion.empathetic;

      case 'APOLOGETIC':
      case 'XIN LOI':
      case 'XIN_LOI':
      case 'SAD':
      case 'BUON':
        return AdamEmotion.sad;

      case 'INTERESTED':
      case 'QUAN TAM':
      case 'QUAN_TAM':
      case 'ATTENTIVE':
      case 'CHAM CHU':
      case 'CHAM_CHU':
      case 'LISTENING_ATTENTIVE':
        return AdamEmotion.attentive;

      case 'PROUD':
      case 'TU HAO':
      case 'TU_HAO':
      case 'DETERMINED':
      case 'QUYET TAM':
      case 'QUYET_TAM':
      case 'KIEN QUYET':
      case 'KIEN_QUYET':
        return AdamEmotion.determined;

      case 'CONFIDENT':
      case 'TU TIN':
      case 'TU_TIN':
      case 'ENCOURAGING':
      case 'ENCOURAGE':
      case 'KHICH LE':
      case 'KHICH_LE':
        return AdamEmotion.encouraging;

      // Base & Retained Canonical Emotions
      case 'HAPPY':
      case 'VUI':
        return AdamEmotion.happy;
      case 'NGAC NHIEN':
      case 'SURPRISED':
      case 'SURPRISE':
        return AdamEmotion.surprised;
      case 'ANGRY':
      case 'TUC GIAN':
        return AdamEmotion.angry;
      case 'BIG SMILE':
      case 'BIG_SMILE':
      case 'CUOI LON':
        return AdamEmotion.bigSmile;
      case 'BUON NGU':
      case 'SLEEPY':
        return AdamEmotion.sleepy;
      case 'BUON2':
      case 'CRYING':
      case 'SAD2':
      case 'KHOC':
        return AdamEmotion.crying;
      case 'CAM LANG':
      case 'SPEECHLESS':
      case 'MUTE':
        return AdamEmotion.speechless;
      case 'CHAM HOI':
      case 'QUESTION':
      case 'CURIOUS':
      case 'HOI CHAM':
        return AdamEmotion.curious;
      case 'DO MO HOI':
      case 'SWEATING':
      case 'SWEAT':
        return AdamEmotion.sweating;
      case 'DO XET':
      case 'SCRUTINIZING':
      case 'SUSPICIOUS':
        return AdamEmotion.scrutinizing;
      case 'DUA MAT':
      case 'EYE_ROLL':
      case 'EYEROLL':
        return AdamEmotion.eyeRoll;
      case 'HOA MAT':
      case 'DIZZY':
        return AdamEmotion.dizzy;
      case 'KO CHIU DAU':
      case 'CANNOT_BEAR':
      case 'REFUSING':
        return AdamEmotion.refusing;
      case 'NHAY MAT':
      case 'BLINK':
      case 'WINK':
      case 'WINKING':
        return AdamEmotion.winking;
      case 'SIEU TUC GIAN':
      case 'SUPER_ANGRY':
      case 'FURIOUS':
        return AdamEmotion.superAngry;
      case 'THINKING':
      case 'SUY NGHI':
        return AdamEmotion.thinking;
      case 'WELCOMING':
      case 'WELCOME':
      case 'CHAO DON':
      case 'CHAO_DON':
        return AdamEmotion.welcoming;
      case 'FOCUSED':
      case 'FOCUS':
      case 'TAP TRUNG':
      case 'TAP_TRUNG':
        return AdamEmotion.focused;
      case 'EXPLAINING':
      case 'EXPLAIN':
      case 'GIAI THICH':
      case 'GIAI_THICH':
        return AdamEmotion.explaining;
      case 'FRIENDLY':
      case 'THAN THIEN':
      case 'THAN_THIEN':
        return AdamEmotion.friendly;
      case 'PUZZLED':
      case 'BAN KHOAN':
      case 'BAN_KHOAN':
      case 'KHO HIEU':
      case 'KHO_HIEU':
        return AdamEmotion.puzzled;
      case 'SKEPTICAL':
      case 'HOAI NGHI':
      case 'HOAI_NGHI':
      case 'NGHI HOAC':
      case 'NGHI_HOAC':
        return AdamEmotion.skeptical;
      case 'AMAZED':
      case 'KINH NGAC':
      case 'KINH_NGAC':
      case 'SUNG SOT':
      case 'SUNG_SOT':
        return AdamEmotion.amazed;

      // 14 Cảm xúc mới đã duyệt
      case 'CALM':
      case 'BINH TAM':
      case 'BINH_TAM':
        return AdamEmotion.calm;
      case 'LISTENING':
      case 'LANG NGHE':
      case 'LANG_NGHE':
        return AdamEmotion.listening;
      case 'ACKNOWLEDGING':
      case 'DA HIEU':
      case 'DA_HIEU':
      case 'HIEU':
        return AdamEmotion.acknowledging;
      case 'EUREKA':
      case 'A RA ROI':
      case 'A_RA_ROI':
      case 'PHAT HIEN':
      case 'PHAT_HIEN':
        return AdamEmotion.eureka;
      case 'PROCESSING':
      case 'DANG XU LY':
      case 'DANG_XU_LY':
      case 'XU LY':
      case 'XU_LY':
        return AdamEmotion.processing;
      case 'SHY':
      case 'E DE':
      case 'E_DE':
      case 'NGAI NGUNG':
      case 'NGAI_NGUNG':
        return AdamEmotion.shy;
      case 'EMBARRASSED':
      case 'NGUONG NGUNG':
      case 'NGUONG_NGUNG':
      case 'XAU HO':
      case 'XAU_HO':
        return AdamEmotion.embarrassed;
      case 'FEARFUL':
      case 'SO HAI':
      case 'SO_HAI':
      case 'LO SO':
      case 'LO_SO':
        return AdamEmotion.fearful;
      case 'DISGUSTED':
      case 'KHO CHIU':
      case 'KHO_CHIU':
      case 'GHE TOM':
      case 'GHE_TOM':
        return AdamEmotion.disgusted;
      case 'BORED':
      case 'CHAN':
      case 'CHAN_NAN':
      case 'CHAN_CHUONG':
        return AdamEmotion.bored;
      case 'MISCHIEVOUS':
      case 'TINH NGHICH':
      case 'TINH_NGHICH':
      case 'QUAY':
      case 'NGHICH NGOM':
      case 'NGHICH_NGOM':
        return AdamEmotion.mischievous;
      case 'LAUGHING':
      case 'CUOI TO':
      case 'CUOI_TO':
      case 'CUOI KHOA KHOA':
      case 'CUOI_KHOA_KHOA':
        return AdamEmotion.laughing;
      case 'CAUTIOUS':
      case 'DE CHUNG':
      case 'DE_CHUNG':
      case 'CAN THAN':
      case 'CAN_THAN':
        return AdamEmotion.cautious;
      case 'OVERLOADED':
      case 'QUA TAI':
      case 'QUA_TAI':
        return AdamEmotion.overloaded;

      default:
        return AdamEmotion.normal;
    }
  }
}
