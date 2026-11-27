#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "../battery_estimator.h"
#include "../nav_protocol.h"

static float adcMvForPackV(float pack_v) {
    return (pack_v - battery_config::VOLTAGE_OFFSET) /
           (0.001f * battery_config::DIVIDER * battery_config::VOLTAGE_GAIN);
}

static void assertNear(float a, float b, float tol, const char *msg) {
    if (!(fabsf(a - b) <= tol)) {
        fprintf(stderr, "FAIL %s: got=%.4f expected=%.4f tol=%.4f\n", msg, a, b, tol);
        assert(false);
    }
}

static void testOcvTable() {
    // Clamp below 0% and above 100%
    assertNear(BatteryEstimator::percentAt(18.00f), 0.0f, 1e-4f, "clamp low");
    assertNear(BatteryEstimator::percentAt(19.80f), 0.0f, 1e-4f, "0% point");
    assertNear(BatteryEstimator::percentAt(24.20f), 100.0f, 1e-4f, "100% point");
    assertNear(BatteryEstimator::percentAt(25.20f), 100.0f, 1e-4f, "clamp high");
    assert(isnan(BatteryEstimator::percentAt(NAN)));

    // Exact breakpoints
    for (unsigned i = 0; i < battery_config::OCV_POINTS; ++i) {
        assertNear(BatteryEstimator::percentAt(battery_config::PACK_V[i]),
                   battery_config::SOC[i], 1e-3f, "breakpoint");
    }

    // Midpoint interpolation: between 23.10 (67.6) and 23.70 (85.3) -> 23.40 = 76.45
    assertNear(BatteryEstimator::percentAt(23.40f), 76.45f, 0.05f, "midpoint");
}

static void testRestStableHoldAndRateLimit() {
    BatteryEstimator est;
    uint32_t ms = 1000;
    float mv_2310 = adcMvForPackV(23.10f); // 67.6%

    // Warmup 4 samples -> still invalid
    for (int i = 0; i < 4; ++i) {
        est.update(mv_2310, false, ms);
        ms += 50;
    }
    auto v = est.snapshot(ms);
    assert(!v.valid);
    assert(!v.soc_valid);
    assert(v.percent_state == BAT_STATE_UNKNOWN);

    // 5th sample -> valid voltage, settling (no fake %)
    est.update(mv_2310, false, ms);
    ms += 50;
    v = est.snapshot(ms);
    assert(v.valid);
    assert(!v.soc_valid);
    assert(v.percent_state == BAT_STATE_SETTLING);

    // Feed 10.5 s at rest & stable -> first qualified estimate snaps immediately to 67.6%
    for (int i = 0; i < 210; ++i) {
        est.update(mv_2310, false, ms);
        ms += 50;
    }
    v = est.snapshot(ms);
    assert(v.valid && v.soc_valid && !v.held);
    assert(v.percent_state == BAT_STATE_LIVE);
    assertNear(v.percent, 67.6f, 0.2f, "first qualified snap");

    // Simulate motor load with voltage sag to 21.00 V -> percent MUST hold at 67.6%
    float mv_2100 = adcMvForPackV(21.00f);
    for (int i = 0; i < 100; ++i) {
        est.update(mv_2100, true, ms);
        ms += 50;
    }
    v = est.snapshot(ms);
    assert(v.valid && v.soc_valid && v.held);
    assert(v.percent_state == BAT_STATE_HELD);
    assertNear(v.percent, 67.6f, 0.2f, "held during load");

    // Stop motors at 22.80 V (55.9%). Wait 10.5s rest+stable, then check rate limit (0.2 %/s)
    float mv_2280 = adcMvForPackV(22.80f);
    for (int i = 0; i < 200; ++i) { // 10s
        est.update(mv_2280, false, ms);
        ms += 50;
    }
    float p_before = est.snapshot(ms).percent;
    for (int i = 0; i < 100; ++i) { // 5s -> max 1.0% drop
        est.update(mv_2280, false, ms);
        ms += 50;
    }
    float p_after = est.snapshot(ms).percent;
    assert(p_after < p_before);
    assert((p_before - p_after) <= 1.15f);
}

static void testWarningHysteresisAndStale() {
    BatteryEstimator est;
    uint32_t ms = 1000;
    float mv_2250 = adcMvForPackV(22.50f); // 44.1%
    for (int i = 0; i < 240; ++i) { est.update(mv_2250, false, ms); ms += 50; }
    assert(est.snapshot(ms).warning == 0);

    // Drop to 21.40 V (~16.7%, <=20%) -> warning 1 only after 5s confirmation
    float mv_low = adcMvForPackV(21.40f);
    for (int i = 0; i < 80; ++i) { est.update(mv_low, false, ms); ms += 50; } // 4s
    // Still confirming (or settling EMA/band)
    for (int i = 0; i < 300; ++i) { est.update(mv_low, false, ms); ms += 50; } // 15s
    assert(est.snapshot(ms).warning == 1);

    // Rise gently to 21.65 V (~21.6%, between 20% and 23%) -> hysteresis keeps warning == 1
    // (Ramp smoothly over 10s so it is not a sudden +0.25V charger plug-in step.)
    for (int i = 0; i < 200; ++i) {
        float v_r = 21.40f + 0.25f * ((float)i / 200.0f);
        est.update(adcMvForPackV(v_r), false, ms);
        ms += 50;
    }
    float mv_hyst = adcMvForPackV(21.65f);
    for (int i = 0; i < 300; ++i) { est.update(mv_hyst, false, ms); ms += 50; }
    assert(est.snapshot(ms).warning == 1);

    // Drop to 20.90 V (~7.8%, <=10%) -> warning 2 after confirm
    float mv_crit = adcMvForPackV(20.90f);
    for (int i = 0; i < 400; ++i) { est.update(mv_crit, false, ms); ms += 50; }
    assert(est.snapshot(ms).warning == 2);

    // Rise gently to 21.15 V (~11.8%, <=13%) -> hysteresis keeps warning == 2
    for (int i = 0; i < 200; ++i) {
        float v_r = 20.90f + 0.25f * ((float)i / 200.0f);
        est.update(adcMvForPackV(v_r), false, ms);
        ms += 50;
    }
    float mv_hyst2 = adcMvForPackV(21.15f);
    for (int i = 0; i < 300; ++i) { est.update(mv_hyst2, false, ms); ms += 50; }
    assert(est.snapshot(ms).warning == 2);

    // Stale check: snapshot > 1.5s later is invalid
    auto stale_v = est.snapshot(ms + 2000);
    assert(!stale_v.valid);
    assert(stale_v.percent_state == BAT_STATE_UNKNOWN);

    // Single transient NaN sample tolerated (< STALE_MS); sustained NaN (> STALE_MS) -> invalid
    est.update(NAN, false, ms + 50);
    assert(est.snapshot(ms + 50).valid);
    est.update(NAN, false, ms + 2000);
    assert(!est.snapshot(ms + 2000).valid);
}

static void testChargingPathAndUnplugHold() {
    BatteryEstimator est;
    uint32_t ms = 1000;
    // Settle at 22.80 V (~55.9%) for 12 s
    for (int i = 0; i < 240; ++i) {
        est.update(adcMvForPackV(22.80f), false, ms);
        ms += 50;
    }
    auto v0 = est.snapshot(ms);
    assert(v0.valid && v0.soc_valid);
    assertNear(v0.percent, 55.9f, 0.3f, "pre-charge baseline");

    // Plug charger: jump +0.30 V -> 23.10 V, hold 6 s to confirm CHARGING(step)
    for (int i = 0; i < 120; ++i) {
        est.update(adcMvForPackV(23.10f), false, ms);
        ms += 50;
    }
    auto vc = est.snapshot(ms);
    assert(vc.charge_state == CHG_CHARGING);
    assert(vc.percent_state == BAT_STATE_CHARGING);
    // Compensated voltage (23.10 - 0.30 = 22.80) keeps % near 55.9%, not jumping to 67.6%
    assert(vc.percent < 58.0f);

    // Single bad ADC sample does not wipe CHARGING
    est.update(NAN, false, ms);
    ms += 50;
    assert(est.snapshot(ms).charge_state == CHG_CHARGING);

    // While charging, voltage rises to 23.40 V -> percent increases, never drops
    float p_prev = est.snapshot(ms).percent;
    for (int i = 0; i < 100; ++i) {
        est.update(adcMvForPackV(23.40f), false, ms);
        ms += 50;
    }
    float p_rising = est.snapshot(ms).percent;
    assert(p_rising >= p_prev);

    // Unplug charger: drop -0.35 V -> 23.05 V -> enters 60 s unplug hold
    for (int i = 0; i < 120; ++i) {
        est.update(adcMvForPackV(23.05f), false, ms);
        ms += 50;
    }
    auto vu = est.snapshot(ms);
    assert(vu.charge_state == CHG_NOT_CHARGING);
    assert(vu.percent_state == BAT_STATE_HELD);
    float p_held = vu.percent;

    // 30 s later (still inside 60 s hold) -> percent must remain held
    for (int i = 0; i < 600; ++i) {
        est.update(adcMvForPackV(22.50f), false, ms);
        ms += 50;
    }
    assert(est.snapshot(ms).percent_state == BAT_STATE_HELD);
    assertNear(est.snapshot(ms).percent, p_held, 0.01f, "60s unplug hold");
}

static void testNavFormatB() {
    char line[160];
    int n = nav_format_b(line, sizeof(line), 7, "A1B2C3D4", 23280, 720, 725, 0, 2, 0x13, 1, 2147, 42);
    assert(n > 0 && n < (int)sizeof(line));
    // Matches golden vector b_packets[0] in tests/protocol_vectors.json
    assert(strcmp(line, "$B,7,A1B2C3D4,23280,720,725,0,2,19,1,2147,42,49FB") == 0);
}

int main() {
    testOcvTable();
    testRestStableHoldAndRateLimit();
    testWarningHysteresisAndStale();
    testChargingPathAndUnplugHold();
    testNavFormatB();
    printf("BATTERY_ESTIMATOR_PASS cases=5\n");
    return 0;
}
