#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <limits>
#include <string>

#ifdef NDEBUG
#error Build with assertions enabled
#endif

#include "../dual_v2_core.h"
#include "../nav_protocol.h"

static unsigned cases = 0;

static D2Core ready() {
    D2Core c;
    d2_init(c, 0);
    for (unsigned ms = 20; ms <= 300; ms += 20) {
        c.heartbeat_ms = ms;
        d2_step(c, 0, 0, ms);
    }
    assert(d2_stationary(c, 300));
    return c;
}

// P1: nav_protocol.h CRC16 + golden protocol_vectors.json check
static void test_p1_protocol_vectors() {
    const char *std_str = "123456789";
    assert(nav_crc16_ccitt((const uint8_t *)std_str, 9) == 0x29B1);

    // Check golden vectors from protocol_vectors.json exist in file (resolved via __FILE__)
    std::string src_path(__FILE__);
    size_t slash = src_path.find_last_of("/\\");
    std::string dir = (slash == std::string::npos) ? "." : src_path.substr(0, slash);
    std::ifstream f(dir + "/protocol_vectors.json");
    assert(f.good());
    std::string content((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    assert(content.find("1 VEL 2.5000 -1.2500 51039") != std::string::npos);
    assert(content.find("42 VEL 0.0000 0.0000 50692") != std::string::npos);
    assert(content.find("$T,10,320,998,-499,60.000,-30.000,0.12500,1,5,0,210.5,180.0,69A5") != std::string::npos);

    // Verify nav_vel_crc_ok
    assert(nav_vel_crc_ok("1 VEL 2.5000 -1.2500 51039"));
    assert(nav_vel_crc_ok("42 VEL 0.0000 0.0000 50692"));
    assert(!nav_vel_crc_ok("1 VEL 2.5000 -1.2500 51038"));
    assert(!nav_vel_crc_ok("1 VEL 2.5000"));
    assert(!nav_vel_crc_ok("1 STATUS"));

    // Verify nav_format_t
    char buf[160];
    int n = nav_format_t(buf, sizeof(buf), 10, 320, 998, -499, 60.0f, -30.0f, 0.125f, true, 5, 0, 210.5f, 180.0f);
    assert(n > 0);
    assert(std::strcmp(buf, "$T,10,320,998,-499,60.000,-30.000,0.12500,1,5,0,210.5,180.0,69A5") == 0);
    cases++;
}

// V1 & V2: Admission rules & stationary check
static void test_v1_v2_admission() {
    auto c = ready();
    // VEL(0, 0) from IDLE returns true, stays IDLE, outputs off
    assert(d2_vel_command(c, 0.0f, 0.0f, 300));
    assert(c.state == D2_IDLE && !c.outputs);

    // Reject NaN / Inf / >100 rad/s
    assert(!d2_vel_command(c, std::numeric_limits<float>::quiet_NaN(), 1.0f, 300));
    assert(!d2_vel_command(c, 101.0f, 1.0f, 300));

    // V2: Not stationary -> reject
    D2Core moving = ready();
    moving.rpm[0] = 5.0f;
    assert(!d2_vel_command(moving, 2.0f, 2.0f, 300));

    // Reject from MOVE or FAULT
    D2Core in_move = ready();
    assert(d2_start_distance(in_move, 0.5f, 0.2f, 10.0f, 300, 1));
    assert(!d2_vel_command(in_move, 2.0f, 2.0f, 300));

    D2Core faulted = ready();
    d2_fault(faulted, D2_WATCHDOG);
    assert(!d2_vel_command(faulted, 2.0f, 2.0f, 300));

    // Valid admission IDLE -> D2_VEL
    assert(d2_vel_command(c, 2.0f, 2.0f, 300));
    assert(c.state == D2_VEL && c.outputs);
    cases += 2;
}

// V3 & V4: Unit conversion, deadband, and proportional scaling
static void test_v3_v4_units_and_scaling() {
    auto c = ready();
    // Deadband: 0.1 rad/s (~0.955 RPM < 1.9 RPM) -> 0
    assert(d2_vel_command(c, 0.1f, 0.1f, 300));
    assert(c.state == D2_IDLE && !c.outputs);

    // 2*pi rad/s -> 60 RPM
    assert(d2_vel_command(c, 2.0f * D2_PI, -D2_PI, 300));
    assert(c.state == D2_VEL);
    assert(std::fabs(c.vel.target_rpm[0] - 60.0f) < 1e-3f);
    assert(std::fabs(c.vel.target_rpm[1] - (-30.0f)) < 1e-3f);
    assert(!c.vel.scaled);

    // V4: Proportional scaling VEL(20, 10) rad/s (~190.99, 95.49 RPM > 114.592 max_rpm)
    auto c2 = ready();
    assert(d2_vel_command(c2, 20.0f, 10.0f, 300));
    assert(c2.vel.scaled);
    assert(std::fabs(c2.vel.target_rpm[0] - c2.max_rpm) < 1e-3f);
    assert(std::fabs(c2.vel.target_rpm[1] - 0.5f * c2.max_rpm) < 1e-3f);
    cases += 2;
}

// V5: Independent wheel signs & d2_legs H-bridge mapping
static void test_v5_independent_signs() {
    auto c = ready();
    assert(d2_vel_command(c, 3.0f, -3.0f, 300));
    assert(c.vel.sign[0] == 1 && c.vel.sign[1] == -1);
    assert(d2_drive_sign(c, 0) == 1 && d2_drive_sign(c, 1) == -1);

    uint16_t a0 = 0, b0 = 0, a1 = 0, b1 = 0;
    d2_legs(100.0f, d2_drive_sign(c, 0) * (-1), a0, b0);
    d2_legs(100.0f, d2_drive_sign(c, 1) * (1), a1, b1);
    assert(a0 == 0 && b0 == 100);
    assert(a1 == 0 && b1 == 100);
    cases++;
}

// Helper: PWM-driven 80ms first-order wheel plant with optional load disturbance
static void step_pwm_plant(const D2Core &c, double plant_rpm[2], double raw_enc[2], float dt_s, const float load_rpm[2] = nullptr) {
    for (int i = 0; i < 2; i++) {
        float pwm = c.outputs ? c.pwm[i] : 0.0f;
        float deadzone = c.tune[i].offset;
        float slope = c.tune[i].slope;
        float mag_ss = (pwm > deadzone) ? ((pwm - deadzone) / slope) : 0.0f;
        if (load_rpm && mag_ss > 0.0f) {
            mag_ss = std::fmax(0.0f, mag_ss - load_rpm[i]);
        }
        double target_ss = (double)c.vel.sign[i] * (double)mag_ss;
        // 80ms mechanical time constant
        double alpha = dt_s / (0.08 + dt_s);
        plant_rpm[i] += alpha * (target_ss - plant_rpm[i]);
        double counts_step = (plant_rpm[i] / 60.0) * dt_s * D2_CPR;
        raw_enc[i] += (i == 0 ? -1.0 : 1.0) * counts_step;
    }
}

// V6: First-order PWM-driven plant tracking with load disturbance & slew bound
static void test_v6_plant_tracking() {
    auto c = ready();
    auto c_ff_only = ready();
    c_ff_only.tune[0].kp = c_ff_only.tune[0].ki = 0.0f;
    c_ff_only.tune[1].kp = c_ff_only.tune[1].ki = 0.0f;

    double raw_enc[2] = {0.0, 0.0}, raw_enc_ff[2] = {0.0, 0.0};
    double plant_rpm[2] = {0.0, 0.0}, plant_rpm_ff[2] = {0.0, 0.0};
    float prev_pwm[2] = {0.0f, 0.0f};
    const float load_disturbance[2] = {4.0f, 3.0f}; // Unmodeled load requiring PI feedback action

    for (unsigned k = 1; k <= 400; k++) {
        unsigned ms = 300 + k * 20;
        assert(d2_vel_command(c, 4.0f, 3.0f, ms));
        assert(d2_vel_command(c_ff_only, 4.0f, 3.0f, ms));
        step_pwm_plant(c, plant_rpm, raw_enc, 0.02f, load_disturbance);
        step_pwm_plant(c_ff_only, plant_rpm_ff, raw_enc_ff, 0.02f, load_disturbance);
        d2_step(c, llround(raw_enc[0]), llround(raw_enc[1]), ms);
        d2_step(c_ff_only, llround(raw_enc_ff[0]), llround(raw_enc_ff[1]), ms);
        assert(c.state == D2_VEL && c.fault == D2_NONE);
        for (int i = 0; i < 2; i++) {
            assert(std::fabs(c.pwm[i] - prev_pwm[i]) <= c.slew + 1e-4f);
            prev_pwm[i] = c.pwm[i];
        }
    }
    float tgt0 = 4.0f * 60.0f / (2.0f * D2_PI);
    float tgt1 = 3.0f * 60.0f / (2.0f * D2_PI);
    // Without PI (feedforward only), load disturbance causes > 2.5 RPM error:
    assert(std::fabs(c_ff_only.rpm[0] - tgt0) > 3.0f);
    assert(std::fabs(c_ff_only.rpm[1] - tgt1) > 2.5f);
    // With PI controller active, error is significantly reduced on both wheels:
    assert(std::fabs(c.rpm[0] - tgt0) < 1.0f);
    assert(std::fabs(c.rpm[1] - tgt1) < 1.8f);
    cases++;
}

// V7, V8, V20: Safe reversal through zero (including 0.6 m/s cooperative plant) and reversal fault
static void test_v7_v8_reversal() {
    auto c = ready();
    double raw_enc[2] = {0.0, 0.0};
    double plant_rpm[2] = {0.0, 0.0};
    // Spin forward first
    for (unsigned k = 1; k <= 35; k++) {
        unsigned ms = 300 + k * 20;
        assert(d2_vel_command(c, 4.0f, 4.0f, ms));
        step_pwm_plant(c, plant_rpm, raw_enc, 0.02f);
        d2_step(c, llround(raw_enc[0]), llround(raw_enc[1]), ms);
    }
    assert(c.vel.sign[0] == 1 && c.rpm[0] > 30.0f);

    // Command reverse (-4.0 rad/s) on wheel 0 while cooperative PWM plant decelerates to stop
    bool flipped = false;
    unsigned spinning_forward_ticks = 0;
    for (unsigned k = 36; k <= 110; k++) {
        unsigned ms = 300 + k * 20;
        assert(d2_vel_command(c, -4.0f, 4.0f, ms));
        step_pwm_plant(c, plant_rpm, raw_enc, 0.02f);
        d2_step(c, llround(raw_enc[0]), llround(raw_enc[1]), ms);
        if (c.rpm[0] > 1.5f) {
            spinning_forward_ticks++;
            // Must NEVER flip sign to -1 while wheel is still spinning forward > 1.5 RPM
            assert(c.vel.sign[0] == 1);
        }
        if (c.vel.sign[0] == -1) {
            flipped = true;
        }
    }
    assert(spinning_forward_ticks >= 5);
    assert(flipped && c.vel.sign[0] == -1 && c.rpm[0] < -25.0f && c.fault == D2_NONE);

    // V20: High-speed reversal from 0.40 m/s (8 rad/s) and 0.60 m/s (12 rad/s) with 80ms cooperative plant
    const float high_speeds[2] = {8.0f, 12.0f};
    for (float w_cmd : high_speeds) {
        auto ch = ready();
        double enc_h[2] = {0.0, 0.0};
        double rpm_h[2] = {0.0, 0.0};
        // Reach steady-state forward cruise (+w_cmd, -w_cmd)
        for (unsigned k = 1; k <= 60; k++) {
            unsigned ms = 300 + k * 20;
            assert(d2_vel_command(ch, w_cmd, -w_cmd, ms));
            step_pwm_plant(ch, rpm_h, enc_h, 0.02f);
            d2_step(ch, llround(enc_h[0]), llround(enc_h[1]), ms);
            assert(ch.fault == D2_NONE);
        }
        assert(ch.rpm[0] > 60.0f && ch.rpm[1] < -60.0f);

        // Reverse both wheels (-w_cmd, +w_cmd)
        for (unsigned k = 61; k <= 160; k++) {
            unsigned ms = 300 + k * 20;
            assert(d2_vel_command(ch, -w_cmd, w_cmd, ms));
            step_pwm_plant(ch, rpm_h, enc_h, 0.02f);
            d2_step(ch, llround(enc_h[0]), llround(enc_h[1]), ms);
            assert(ch.state == D2_VEL && ch.fault == D2_NONE);
            if (ch.rpm[0] > 1.5f) assert(ch.vel.sign[0] == 1);
            if (ch.rpm[1] < -1.5f) assert(ch.vel.sign[1] == -1);
        }
        assert(ch.vel.sign[0] == -1 && ch.vel.sign[1] == 1);
        assert(ch.rpm[0] < -60.0f && ch.rpm[1] > 60.0f);
    }

    // V8: Plant keeps spinning forward despite reverse command -> D2_VEL_REVERSAL
    auto c2 = ready();
    raw_enc[0] = raw_enc[1] = 0.0;
    for (unsigned k = 1; k <= 20; k++) {
        unsigned ms = 300 + k * 20;
        assert(d2_vel_command(c2, 4.0f, 4.0f, ms));
        for (int i = 0; i < 2; i++) raw_enc[i] += (i == 0 ? -1.0 : 1.0) * (35.0 / 60.0) * 0.02 * D2_CPR;
        d2_step(c2, llround(raw_enc[0]), llround(raw_enc[1]), ms);
    }
    for (unsigned k = 21; k <= 70; k++) {
        unsigned ms = 300 + k * 20;
        d2_vel_command(c2, -4.0f, 4.0f, ms);
        // External force keeps spinning wheel 0 forward at constant 35 RPM even when PWM=0
        for (int i = 0; i < 2; i++) raw_enc[i] += (i == 0 ? -1.0 : 1.0) * (35.0 / 60.0) * 0.02 * D2_CPR;
        d2_step(c2, llround(raw_enc[0]), llround(raw_enc[1]), ms);
        if (c2.state == D2_FAULT) break;
    }
    assert(c2.state == D2_FAULT && c2.fault == D2_VEL_REVERSAL && !c2.outputs);
    cases += 3;
}

// V9, V10, V11: Command timeout -> IDLE vs Watchdog fault, HEARTBEAT does not revive stale VEL
static void test_v9_v10_v11_timeouts() {
    // V9 & V11: Stop sending VEL, keep sending HEARTBEAT -> soft timeout @ 150ms -> ramps down -> IDLE (no fault)
    auto c = ready();
    assert(d2_vel_command(c, 3.0f, 3.0f, 300));
    d2_step(c, 0, 0, 320);
    for (unsigned ms = 340; ms <= 900; ms += 20) {
        c.heartbeat_ms = ms; // HEARTBEAT only
        d2_step(c, 0, 0, ms);
    }
    assert(c.vel.timed_out);
    assert(c.state == D2_IDLE && c.fault == D2_NONE && !c.outputs);

    // V10: Withhold both VEL and HEARTBEAT -> D2_WATCHDOG at >480ms
    auto c2 = ready();
    assert(d2_vel_command(c2, 3.0f, 3.0f, 300));
    for (unsigned ms = 320; ms <= 820; ms += 20) {
        // Keep wheel moving slightly so it doesn't exit to IDLE before 480ms
        int64_t raw0 = -(int64_t)((ms - 300) / 10);
        int64_t raw1 = (int64_t)((ms - 300) / 10);
        d2_step(c2, raw0, raw1, ms);
        if (c2.state == D2_FAULT) break;
    }
    assert(c2.state == D2_FAULT && c2.fault == D2_WATCHDOG && !c2.outputs);
    cases += 3;
}

// V12: Per-wheel Gain Scheduling (HIGH 0.5 m/s vs LOW 0.2 m/s)
static void test_v12_gain_scheduling() {
    auto c = ready();
    float w_high = 0.5f / 0.05f; // 10 rad/s (0.5 m/s)
    float w_low = 0.2f / 0.05f;  // 4 rad/s (0.2 m/s)
    assert(d2_vel_command(c, w_high, w_low, 300));
    double raw_enc[2] = {0.0, 0.0};
    for (unsigned k = 1; k <= 15; k++) {
        unsigned ms = 300 + k * 20;
        assert(d2_vel_command(c, w_high, w_low, ms));
        raw_enc[0] -= (90.0 / 60.0) * 0.02 * D2_CPR;
        raw_enc[1] += (38.0 / 60.0) * 0.02 * D2_CPR;
        d2_step(c, llround(raw_enc[0]), llround(raw_enc[1]), ms);
    }
    assert(c.vel.alpha[0] > 0.95f);
    assert(c.vel.alpha[1] == 0.0f);
    cases++;
}

// V13, V14, V15: STALL (800ms), POLARITY, TIMING (dt > 40ms)
static void test_v13_v14_v15_fault_guards() {
    // V13: Stall 800ms
    auto c = ready();
    for (unsigned k = 1; k <= 50; k++) {
        unsigned ms = 300 + k * 20;
        d2_vel_command(c, 5.0f, 5.0f, ms);
        d2_step(c, 0, 0, ms); // Encoders stuck at 0
        if (c.state == D2_FAULT) break;
    }
    assert(c.state == D2_FAULT && (c.fault == D2_STALL1 || c.fault == D2_STALL2));

    // V14: Polarity fault
    auto c2 = ready();
    for (unsigned k = 1; k <= 15; k++) {
        unsigned ms = 300 + k * 20;
        d2_vel_command(c2, 5.0f, 5.0f, ms);
        // Wheel 0 spins backward strongly while commanded forward
        int64_t raw0 = (int64_t)(k * 15); // raw0 > 0 means vehicle-frame counts[0] < 0
        int64_t raw1 = (int64_t)(k * 15);
        d2_step(c2, raw0, raw1, ms);
        if (c2.state == D2_FAULT) break;
    }
    assert(c2.state == D2_FAULT && c2.fault == D2_POLARITY);

    // V15: Timing fault (dt > 40ms)
    auto c3 = ready();
    assert(d2_vel_command(c3, 3.0f, 3.0f, 300));
    d2_step(c3, 0, 0, 320);
    c3.heartbeat_ms = 370;
    d2_step(c3, 0, 0, 370); // dt = 50ms > 40ms
    assert(c3.state == D2_FAULT && c3.fault == D2_TIMING);
    cases += 3;
}

// V16, V17, V18, V19: SOFT_STOP, IMU independence, C8 isolation after VEL, STOP
static void test_v16_to_v19_lifecycle_and_isolation() {
    // V16 & V17: IMU nullptr works, high_ctrl stays inactive, SOFT_STOP latches until IDLE
    auto c = ready();
    assert(d2_vel_command(c, 8.0f, 8.0f, 300));
    d2_step(c, -10, 10, 320, nullptr);
    assert(!c.high_ctrl.active && !c.high_ctrl.used_in_run);

    d2_soft_stop(c, 320);
    assert(c.vel.soft_stop);
    assert(!d2_vel_command(c, 3.0f, 3.0f, 340)); // Rejected while soft_stop latched
    for (unsigned ms = 340; ms <= 700; ms += 20) {
        c.heartbeat_ms = ms;
        d2_step(c, -10, 10, ms, nullptr);
    }
    assert(c.state == D2_IDLE && !c.outputs);

    // V18: After VEL returns to IDLE, MOVE_DIST runs identically to a fresh core with the same encoder history
    D2Core fresh = ready();
    for (unsigned ms = 320; ms <= 700; ms += 20) {
        fresh.heartbeat_ms = ms;
        d2_step(fresh, -10, 10, ms, nullptr);
    }
    assert(d2_start_distance(c, 0.5f, 0.25f, 10.0f, 700, 99));
    assert(d2_start_distance(fresh, 0.5f, 0.25f, 10.0f, 700, 99));
    for (unsigned k = 1; k <= 100; k++) {
        unsigned ms = 700 + k * 20;
        c.heartbeat_ms = fresh.heartbeat_ms = ms;
        int64_t r0 = -10 - (int64_t)(k * 4);
        int64_t r1 = 10 + (int64_t)(k * 4);
        d2_step(c, r0, r1, ms, nullptr);
        d2_step(fresh, r0, r1, ms, nullptr);
        assert(c.state == fresh.state && c.fault == fresh.fault);
        assert(std::memcmp(c.pwm, fresh.pwm, sizeof(c.pwm)) == 0);
        assert(std::memcmp(c.effective, fresh.effective, sizeof(c.effective)) == 0);
        assert(std::memcmp(c.distance, fresh.distance, sizeof(c.distance)) == 0);
    }

    // V19: Immediate d2_stop in VEL -> IDLE, outputs off
    auto c2 = ready();
    assert(d2_vel_command(c2, 4.0f, 4.0f, 300));
    d2_stop(c2);
    assert(c2.state == D2_IDLE && !c2.outputs && c2.pwm[0] == 0 && c2.pwm[1] == 0);
    cases += 4;
}

int main() {
    test_p1_protocol_vectors();
    test_v1_v2_admission();
    test_v3_v4_units_and_scaling();
    test_v5_independent_signs();
    test_v6_plant_tracking();
    test_v7_v8_reversal();
    test_v9_v10_v11_timeouts();
    test_v12_gain_scheduling();
    test_v13_v14_v15_fault_guards();
    test_v16_to_v19_lifecycle_and_isolation();
    std::printf("VEL_MODE_PASS cases=%u\n", cases);
    return 0;
}
