/// Trạng thái pin nhận từ Backend AI ADAM qua WebSocket (`type: "battery"`, `v: 1`).
///
/// Bảo toàn `null` cho `percent`, `voltageV`, `charging` — tuyệt đối không đổi `null` thành `0`.
class BatteryStatus {
  final String status; // "ok" | "stale" | "unknown"
  final int? percent; // 0..100 or null
  final String percentState; // "unknown" | "settling" | "live" | "held" | "charging"
  final double? voltageV;
  final int warning; // 0 normal, 1 low (<=20%), 2 critical (<=10%)
  final bool? charging;
  final String chargingSource; // "none" | "heuristic" | "chg_det" | "current"
  final String? chargingBasis; // "step" | "slope" | "full" | null
  final int? ageMs;
  final int seq;
  final String boot;

  const BatteryStatus({
    this.status = 'unknown',
    this.percent,
    this.percentState = 'unknown',
    this.voltageV,
    this.warning = 0,
    this.charging,
    this.chargingSource = 'none',
    this.chargingBasis,
    this.ageMs,
    this.seq = 0,
    this.boot = '',
  });

  static const BatteryStatus unknown = BatteryStatus(status: 'unknown');
  static const BatteryStatus stale = BatteryStatus(status: 'stale');

  bool get isOk => status == 'ok';
  bool get isSettling => isOk && percentState == 'settling' && percent == null;
  bool get isPercentKnown => isOk && percent != null;
  bool get isCharging => isOk && charging == true;

  /// Pill cảnh báo chỉ hiển thị khi status == ok, không đang sạc, và warning 1 hoặc 2.
  bool get shouldShowWarningPill =>
      isOk && !isCharging && (warning == 1 || warning == 2);

  static BatteryStatus fromJson(Map<String, dynamic> data) {
    final rawStatus = (data['status'] ?? 'unknown').toString().trim().toLowerCase();
    final status = (rawStatus == 'ok' || rawStatus == 'stale' || rawStatus == 'unknown')
        ? rawStatus
        : 'unknown';

    final seq = (data['seq'] is num) ? (data['seq'] as num).toInt() : 0;
    final boot = (data['boot'] ?? '').toString().trim();
    final ageMs = (data['age_ms'] is num) ? (data['age_ms'] as num).toInt() : null;

    if (status != 'ok') {
      return BatteryStatus(
        status: status,
        seq: seq,
        boot: boot,
        ageMs: ageMs,
      );
    }

    int? percent;
    final rawPct = data['percent'];
    if (rawPct is num && rawPct.toDouble().isFinite) {
      percent = rawPct.round().clamp(0, 100);
    }

    double? voltageV;
    final rawV = data['voltage_v'];
    if (rawV is num && rawV.toDouble().isFinite && rawV.toDouble() >= 0.0) {
      voltageV = rawV.toDouble();
    }

    final rawWarn = data['warning'];
    final warning = (rawWarn is int && (rawWarn == 0 || rawWarn == 1 || rawWarn == 2))
        ? rawWarn
        : 0;

    final rawCharging = data['charging'];
    final bool? charging = rawCharging is bool ? rawCharging : null;

    final rawPState = (data['percent_state'] ?? 'unknown').toString().trim().toLowerCase();
    const validPStates = {'unknown', 'settling', 'live', 'held', 'charging'};
    final percentState = validPStates.contains(rawPState) ? rawPState : 'unknown';

    final rawSource = (data['charging_source'] ?? 'none').toString().trim().toLowerCase();
    const validSources = {'none', 'heuristic', 'chg_det', 'current'};
    final chargingSource = validSources.contains(rawSource) ? rawSource : 'none';

    final rawBasis = data['charging_basis'];
    String? chargingBasis;
    if (rawBasis is String) {
      final b = rawBasis.trim().toLowerCase();
      if (b == 'step' || b == 'slope' || b == 'full') {
        chargingBasis = b;
      }
    }

    return BatteryStatus(
      status: status,
      percent: percent,
      percentState: percentState,
      voltageV: voltageV,
      warning: warning,
      charging: charging,
      chargingSource: chargingSource,
      chargingBasis: chargingBasis,
      ageMs: ageMs,
      seq: seq,
      boot: boot,
    );
  }

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is BatteryStatus &&
        other.status == status &&
        other.percent == percent &&
        other.percentState == percentState &&
        other.voltageV == voltageV &&
        other.warning == warning &&
        other.charging == charging &&
        other.chargingSource == chargingSource &&
        other.chargingBasis == chargingBasis &&
        other.ageMs == ageMs &&
        other.seq == seq &&
        other.boot == boot;
  }

  @override
  int get hashCode => Object.hash(
        status,
        percent,
        percentState,
        voltageV,
        warning,
        charging,
        chargingSource,
        chargingBasis,
        ageMs,
        seq,
        boot,
      );
}
