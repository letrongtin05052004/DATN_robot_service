#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include "../charge_detector.h"
#include "../battery_estimator.h"

// Deterministic PRNG + Box-Muller Gaussian for reproducible Monte Carlo noise tests.
struct Rng {
    uint64_t state;
    explicit Rng(uint64_t seed) : state(seed ? seed : 0x9E3779B97F4A7C15ULL) {}
    uint64_t nextU64() {
        uint64_t x = state;
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        state = x;
        return x;
    }
    double uniform01() {
        return ((nextU64() >> 11) + 0.5) * (1.0 / 9007199254740992.0);
    }
    float gaussian(float sigma) {
        double u1 = uniform01();
        double u2 = uniform01();
        return (float)(sqrt(-2.0 * log(u1)) * cos(6.283185307179586 * u2)) * sigma;
    }
};

static float adcMvForPackV(float pack_v) {
    return (pack_v - battery_config::VOLTAGE_OFFSET) /
           (0.001f * battery_config::DIVIDER * battery_config::VOLTAGE_GAIN);
}

static void testStepUpAndStepDownClean() {
    ChargeDetector det;
    uint32_t ms = 1000;
    // Rest 6 s at 22.80 V (20 Hz)
    for (int i = 0; i < 120; ++i) {
        auto v = det.update(true, 22.80f, 22.80f, false, ms);
        assert(v.state == CHG_UNKNOWN);
        ms += 50;
    }
    // Plug charger: +0.28 V -> 23.08 V and hold 6 s
    ChargeView last;
    for (int i = 0; i < 120; ++i) {
        last = det.update(true, 23.08f, 23.08f, false, ms);
        ms += 50;
    }
    assert(last.state == CHG_CHARGING);
    assert(last.basis == CHG_BASIS_STEP);
    assert(last.delta_v_step >= 0.20f);

    // Single invalid ADC sample must NOT wipe CHARGING
    auto glitch = det.update(false, NAN, NAN, false, ms);
    assert(glitch.state == CHG_CHARGING);
    ms += 50;

    // Unplug charger: -0.25 V -> 22.83 V and hold 6 s
    bool saw_unplug = false;
    for (int i = 0; i < 120; ++i) {
        last = det.update(true, 22.83f, 22.83f, false, ms);
        if (last.just_unplugged) saw_unplug = true;
        ms += 50;
    }
    assert(saw_unplug);
    assert(last.state == CHG_NOT_CHARGING);
}

static void testMonteCarloNoiseStepUpAndDown(float sigma_v) {
    int detected_up = 0;
    int detected_down = 0;
    const int seeds = 50;
    for (int s = 1; s <= seeds; ++s) {
        Rng rng((uint64_t)s * 100003ULL + (uint64_t)(sigma_v * 10000.0f));
        BatteryEstimator est;
        uint32_t ms = 1000;
        // 8 s steady rest at 22.80 V with Gaussian pack noise
        for (int i = 0; i < 160; ++i) {
            float v = 22.80f + rng.gaussian(sigma_v);
            est.update(adcMvForPackV(v), false, ms);
            ms += 50;
        }
        // Step up +0.25 V -> 23.05 V, must detect within 10 s (200 ticks)
        bool got_up = false;
        for (int i = 0; i < 200; ++i) {
            float v = 23.05f + rng.gaussian(sigma_v);
            est.update(adcMvForPackV(v), false, ms);
            if (est.snapshot(ms).charge_state == CHG_CHARGING) got_up = true;
            ms += 50;
        }
        if (got_up) ++detected_up;

        // Extra 4 s settle at 23.05 V, then step down -0.25 V -> 22.80 V within 10 s
        for (int i = 0; i < 80; ++i) {
            float v = 23.05f + rng.gaussian(sigma_v);
            est.update(adcMvForPackV(v), false, ms);
            ms += 50;
        }
        bool got_down = false;
        for (int i = 0; i < 200; ++i) {
            float v = 22.80f + rng.gaussian(sigma_v);
            est.update(adcMvForPackV(v), false, ms);
            if (est.snapshot(ms).charge_state == CHG_NOT_CHARGING) got_down = true;
            ms += 50;
        }
        if (got_up && got_down) ++detected_down;
    }
    if (detected_up < 48 || detected_down < 48) {
        fprintf(stderr, "FAIL noise sigma=%.3fV: up=%d/50 down=%d/50\n", sigma_v, detected_up, detected_down);
        assert(false);
    }
}

static void testSoftStartRampDetected() {
    Rng rng(42);
    BatteryEstimator est;
    uint32_t ms = 1000;
    // 7 s steady at 22.70 V
    for (int i = 0; i < 140; ++i) {
        est.update(adcMvForPackV(22.70f + rng.gaussian(0.030f)), false, ms);
        ms += 50;
    }
    // 2.5 s soft-start ramp +0.30 V (22.70 -> 23.00 V)
    for (int i = 0; i < 50; ++i) {
        float v = 22.70f + 0.30f * ((float)i / 50.0f) + rng.gaussian(0.030f);
        est.update(adcMvForPackV(v), false, ms);
        ms += 50;
    }
    // Hold at 23.00 V for 6 s -> must detect CHARGING
    bool detected = false;
    for (int i = 0; i < 120; ++i) {
        est.update(adcMvForPackV(23.00f + rng.gaussian(0.030f)), false, ms);
        if (est.snapshot(ms).charge_state == CHG_CHARGING) detected = true;
        ms += 50;
    }
    assert(detected);
}

static void testPiLoadSpikeWithNoiseNoFalsePositive() {
    Rng rng(777);
    BatteryEstimator est;
    uint32_t ms = 1000;
    for (int i = 0; i < 160; ++i) {
        est.update(adcMvForPackV(22.80f + rng.gaussian(0.050f)), false, ms);
        ms += 50;
    }
    // Pi load releases -> +0.06 V jump with 50 mV noise
    for (int i = 0; i < 300; ++i) {
        est.update(adcMvForPackV(22.86f + rng.gaussian(0.050f)), false, ms);
        assert(est.snapshot(ms).charge_state != CHG_CHARGING);
        ms += 50;
    }
}

static void testTwoHoursPureNoiseZeroFalsePositives() {
    Rng rng(20261126ULL);
    BatteryEstimator est;
    uint32_t ms = 1000;
    // 2 hours = 7200 s at 20 Hz = 144000 ticks with sigma = 50 mV
    for (int i = 0; i < 144000; ++i) {
        est.update(adcMvForPackV(23.00f + rng.gaussian(0.050f)), false, ms);
        assert(est.snapshot(ms).charge_state != CHG_CHARGING);
        ms += 50;
    }
}

static void testExponentialRecoveryFastAndSlowNoFalseSlope() {
    // Both fast (tau=120s) and slow (tau=900s) post-motor recovery must NOT trigger CHARGING
    const float taus[2] = {120.0f, 900.0f};
    for (int t = 0; t < 2; ++t) {
        ChargeDetector det;
        uint32_t ms = 1000;
        det.update(true, 22.20f, 22.20f, true, ms);
        ms += 250;
        for (uint32_t step = 0; step <= 3600; ++step) { // 15 min at 4 Hz
            float sec = (float)step * 0.25f;
            float v = 22.40f + 0.25f * (1.0f - expf(-sec / taus[t]));
            auto cv = det.update(true, v, v, false, ms);
            if (cv.state == CHG_CHARGING) {
                fprintf(stderr, "FAIL recovery tau=%.0fs triggered at %.1fs\n", taus[t], sec);
                assert(false);
            }
            ms += 250;
        }
    }
}

static void testBootAlreadyPluggedSlopeRule() {
    ChargeDetector det;
    uint32_t ms = 1000;
    // Constant CC slope: +10 mV/min for 11 minutes
    ChargeView last;
    for (uint32_t step = 0; step <= 2640; ++step) { // 11 min at 4 Hz
        float sec = (float)step * 0.25f;
        float v = 22.50f + 0.010f * (sec / 60.0f);
        last = det.update(true, v, v, false, ms);
        ms += 250;
    }
    assert(last.state == CHG_CHARGING);
    assert(last.basis == CHG_BASIS_SLOPE);

    // Motion forces NOT_CHARGING
    auto m = det.update(true, 22.61f, 22.61f, true, ms + 250);
    assert(m.state == CHG_NOT_CHARGING);
    assert(m.just_unplugged);
}

static void testStepSanityTimeout() {
    ChargeDetector det;
    uint32_t ms = 1000;
    for (int i = 0; i < 120; ++i) { det.update(true, 22.50f, 22.50f, false, ms); ms += 50; }
    // False step +0.20 V that stays flat for 11 minutes at 22.70 V (< 24.05 V)
    ChargeView last;
    for (int i = 0; i < 120; ++i) { last = det.update(true, 22.70f, 22.70f, false, ms); ms += 50; }
    assert(last.state == CHG_CHARGING);
    for (uint32_t s = 0; s <= 660; ++s) {
        last = det.update(true, 22.70f, 22.70f, false, ms);
        ms += 1000;
    }
    assert(last.state == CHG_UNKNOWN);
}

static void testPluggedAt100PercentFloatAndStep() {
    // Case 1: Boot already at 100% unplugged (24.18 V) -> must stay NOT charging
    ChargeDetector det;
    uint32_t ms = 1000;
    for (int i = 0; i < 200; ++i) {
        auto v = det.update(true, 24.18f, 24.18f, false, ms);
        assert(v.state != CHG_CHARGING);
        ms += 50;
    }
    // Plug charger at 100%: small rise to 24.28 V (+0.10 V, above FLOAT_ENTER_V) -> CHARGING within ~6s
    ChargeView last;
    for (int i = 0; i < 140; ++i) {
        last = det.update(true, 24.28f, 24.28f, false, ms);
        ms += 50;
    }
    assert(last.state == CHG_CHARGING);

    // Unplug charger: returns to 24.18 V -> exits CHARGING within ~5s
    bool saw_unplug = false;
    for (int i = 0; i < 140; ++i) {
        last = det.update(true, 24.18f, 24.18f, false, ms);
        if (last.just_unplugged) saw_unplug = true;
        ms += 50;
    }
    assert(saw_unplug);
    assert(last.state == CHG_NOT_CHARGING);
}

int main() {
    testStepUpAndStepDownClean();
    testMonteCarloNoiseStepUpAndDown(0.030f);
    testMonteCarloNoiseStepUpAndDown(0.050f);
    testSoftStartRampDetected();
    testPiLoadSpikeWithNoiseNoFalsePositive();
    testTwoHoursPureNoiseZeroFalsePositives();
    testExponentialRecoveryFastAndSlowNoFalseSlope();
    testBootAlreadyPluggedSlopeRule();
    testStepSanityTimeout();
    testPluggedAt100PercentFloatAndStep();
    printf("CHARGE_DETECTOR_PASS cases=10\n");
    return 0;
}
