#pragma once

// Accepted on 2026-11-10: C8 control algorithms with A1 LOW/HIGH parameters.
// Units/order: Kp, Ki, Kaw, FF PWM/RPM, FF PWM offset, RPM/s, RPM/s^2.
// These are compile-time boot defaults; serial tuning changes RAM only.
namespace robot_config {
static constexpr float LOW_TUNING[2][7] = {
    {3.24f, 1.20f, .50f, 3.13f,   45.90f,   320, 1500},
    {3.33f,  .40f, .50f, 3.2473f, 58.1475f, 320, 1500}
};
static constexpr float HIGH_TUNING[2][7] = {
    {4.35f, 1.20f, .80f, 3.03f,   46.00f,   320, 1500},
    {4.44f,  .40f, .80f, 3.2473f, 58.1475f, 320, 1500}
};
static constexpr float WHEEL_DIAMETER_M = .100f;
static constexpr float TRACK_M = .400f;
static constexpr float MAX_RPM = 114.592f;
static constexpr float MAX_PWM = 470;
static constexpr float PWM_SLEW = 27;
static constexpr float SYNC_KP = 720;
static constexpr float SYNC_MAX_RPM = 18;
static constexpr float DIVERGENCE_M = .040f;
static constexpr float GAIN_TRANSITION_S = .150f;

// Fixed policy: acceleration limiting + IMU heading correction in HIGH.
// Modes 0 and 1 are not accepted by the exported serial protocol.
static constexpr unsigned char HIGH_MODE = 2;
static constexpr float HIGH_A_MAX = .50f;
static constexpr float HIGH_K_YAW = 1.0f;
static constexpr float HIGH_K_RATE = .15f;
static constexpr float HIGH_MAX_OMEGA = .15f;
static constexpr float HIGH_SLEW_OMEGA = .75f;
}

// Battery monitor & software-only charging heuristic defaults.
// Calibrate VOLTAGE_GAIN, VOLTAGE_OFFSET, PACK_V[last], and STEP_UP_V during P0
// under normal Pi 5 + Tablet baseline load.
namespace battery_config {
static constexpr float DIVIDER = 11.0f; // R_top=100k, R_bot=10k; 1k series + 100nF.
static constexpr float VOLTAGE_GAIN = 0.9855f;
static constexpr float VOLTAGE_OFFSET = 0.0f;
static constexpr uint32_t REST_MS = 10000u;
static constexpr uint32_t STABLE_MS = 5000u;
static constexpr uint32_t STALE_MS = 1500u;
static constexpr uint32_t WARNING_MS = 5000u;
static constexpr uint32_t UNPLUG_HOLD_MS = 60000u;
static constexpr float STABLE_BAND_V = 0.12f;
static constexpr float ADC_MIN_MV = 500.0f;
static constexpr float ADC_MAX_MV = 2600.0f;
// 6S Li-ion under Pi 5 + Tablet baseline load: 19.80 V = 0%, 24.20 V = 100%.
// Rescaled linearly from reference 6S OCV curve: new% = (orig% - 2.5) / 0.85.
static constexpr float PACK_V[] = {
    19.80f, 20.40f, 21.00f, 21.60f, 22.20f,
    22.50f, 22.80f, 23.10f, 23.70f, 24.20f
};
static constexpr float SOC[] = {
    0.0f, 2.9f, 8.8f, 20.6f, 32.4f,
    44.1f, 55.9f, 67.6f, 85.3f, 100.0f
};
static constexpr unsigned OCV_POINTS = sizeof(PACK_V) / sizeof(PACK_V[0]);
static constexpr float V100_V = 24.20f;
}

namespace charge_config {
static constexpr uint32_t STEP_REST_MIN_MS = 3000u;
static constexpr float STEP_UP_V = 0.15f;
static constexpr float STEP_DOWN_V = 0.10f;
static constexpr float NEAR_FULL_V = 23.95f;
static constexpr float STEP_UP_FULL_V = 0.08f;
static constexpr float STEP_DOWN_FULL_V = 0.07f;
static constexpr float FLOAT_ENTER_V = 24.24f;
static constexpr float FLOAT_EXIT_V = 24.19f;
static constexpr uint32_t FLOAT_HOLD_MS = 1500u;
static constexpr uint32_t FLOAT_EXIT_MS = 1000u;
static constexpr uint32_t STEP_HOLD_MS = 1000u;
static constexpr float STEP_HOLD_STD_V = 0.035f;
static constexpr uint32_t SLOPE_REST_MIN_MS = 600000u;    // 10 min
static constexpr uint32_t SLOPE_WINDOW_MS = 300000u;      // 5 min
static constexpr float SLOPE_UP_MV_PER_MIN = 4.0f;
static constexpr float SLOPE_RATIO_MIN = 0.80f;
static constexpr uint32_t SLOPE_DOWN_WINDOW_MS = 180000u; // 3 min
static constexpr float SLOPE_DOWN_MV_PER_MIN = -3.0f;
static constexpr float FULL_V_MARGIN = 0.05f;
static constexpr float FULL_SLOPE_ABS_MV_PER_MIN = 1.0f;
static constexpr uint32_t FULL_HOLD_MS = 1200000u;        // 20 min
static constexpr float FULL_DROP_V = 0.12f;
static constexpr uint32_t STEP_SANITY_MS = 600000u;       // 10 min
static constexpr float STEP_SANITY_SLOPE_MV_PER_MIN = 1.0f;
static constexpr float STEP_SANITY_V_HIGH = 24.05f;
static constexpr float DEFAULT_SLOPE_COMP_V = 0.20f;
}
