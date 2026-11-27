#pragma once
#include <stdint.h>
#include <math.h>
#include "firmware_config.h"
#include "charge_detector.h"

enum BatteryPercentState : uint8_t {
    BAT_STATE_UNKNOWN = 0,
    BAT_STATE_SETTLING = 1,
    BAT_STATE_LIVE = 2,
    BAT_STATE_HELD = 3,
    BAT_STATE_CHARGING = 4
};

struct BatteryView {
    bool valid = false;
    bool soc_valid = false;
    bool held = true;
    float voltage = 0.0f;
    float percent = 0.0f;
    float target_percent = 0.0f;
    uint32_t sample_ms = 0;
    uint32_t soc_ms = 0;
    uint8_t warning = 0; // 0 normal, 1 low (<=20%), 2 critical (<=10%)
    BatteryPercentState percent_state = BAT_STATE_UNKNOWN;
    ChargeState charge_state = CHG_UNKNOWN;
    ChargeBasis charge_basis = CHG_BASIS_NONE;
};

static inline bool battery_sample_fresh(uint32_t now, uint32_t sampled) {
    // Core 0 can publish after loop() captured 'now'. Do not turn a small
    // future timestamp into a 49-day-old sample through unsigned subtraction.
    int32_t age = (int32_t)(now - sampled);
    return age >= -100 && age <= (int32_t)battery_config::STALE_MS;
}

class BatteryEstimator {
    BatteryView value;
    ChargeDetector charge_det;
    float samples[5] = {};
    float voltage = 0.0f;
    float stable_low = 0.0f;
    float stable_high = 0.0f;
    unsigned count = 0;
    unsigned index = 0;
    bool rest = false;
    bool filter_ready = false;
    bool stable = false;
    bool warning_pending = false;
    bool unplug_holding = false;
    uint8_t pending_warning = 0;
    uint32_t last_ms = 0;
    uint32_t last_valid_ms = 0;
    bool has_valid_ts = false;
    uint32_t rest_ms = 0;
    uint32_t stable_ms = 0;
    uint32_t warning_ms = 0;
    uint32_t unplug_ms = 0;

    void updateWarning(float target, uint32_t ms) {
        using namespace battery_config;
        uint8_t next = target <= 10.0f ? 2 : (target <= 20.0f ? 1 : 0);
        if (value.warning == 2 && target <= 13.0f) next = 2;
        else if (value.warning >= 1 && target <= 23.0f && next < 1) next = 1;

        if (next == value.warning) {
            warning_pending = false;
        } else {
            if (!warning_pending || pending_warning != next) {
                warning_pending = true;
                pending_warning = next;
                warning_ms = ms;
            }
            if ((uint32_t)(ms - warning_ms) >= WARNING_MS) {
                value.warning = next;
                warning_pending = false;
            }
        }
    }

public:
    static float packVoltage(float adc_mv) {
        return adc_mv * 0.001f * battery_config::DIVIDER * battery_config::VOLTAGE_GAIN +
               battery_config::VOLTAGE_OFFSET;
    }

    static float percentAt(float pack_v) {
        if (!isfinite(pack_v)) return NAN;
        using namespace battery_config;
        if (pack_v <= PACK_V[0]) return SOC[0];
        for (unsigned i = 1; i < OCV_POINTS; ++i) {
            if (pack_v <= PACK_V[i]) {
                return SOC[i - 1] + (SOC[i] - SOC[i - 1]) * (pack_v - PACK_V[i - 1]) / (PACK_V[i] - PACK_V[i - 1]);
            }
        }
        return SOC[OCV_POINTS - 1];
    }

    void update(float adc_mv, bool motor_or_motion, uint32_t ms) {
        using namespace battery_config;
        uint32_t elapsed = (uint32_t)(ms - last_ms);
        bool gap = value.sample_ms != 0 && elapsed > STALE_MS;
        last_ms = ms;
        value.sample_ms = ms;
        value.held = true;

        // Treat missing/railed wiring as unknown, not as a flat battery.
        // Single transient bad ADC sample should not immediately wipe CHARGING state.
        if (!isfinite(adc_mv) || adc_mv < ADC_MIN_MV || adc_mv > ADC_MAX_MV) {
            ChargeView cv = charge_det.update(false, NAN, NAN, motor_or_motion, ms);
            value.charge_state = cv.state;
            value.charge_basis = cv.basis;
            if (!has_valid_ts || (uint32_t)(ms - last_valid_ms) > STALE_MS) {
                value.valid = false;
                value.percent_state = BAT_STATE_UNKNOWN;
                rest = false;
                stable = false;
                count = index = 0;
                filter_ready = false;
                warning_pending = false;
            }
            return;
        }
        has_valid_ts = true;
        last_valid_ms = ms;

        if (gap) {
            rest = false;
            stable = false;
            count = index = 0;
            filter_ready = false;
            warning_pending = false;
            charge_det.reset();
        }

        samples[index] = packVoltage(adc_mv);
        index = (index + 1) % 5;
        if (count < 5) ++count;
        if (count < 5) {
            value.valid = false;
            value.percent_state = BAT_STATE_UNKNOWN;
            return;
        }

        float sorted[5];
        for (unsigned i = 0; i < 5; ++i) sorted[i] = samples[i];
        for (unsigned i = 1; i < 5; ++i) {
            float v = sorted[i];
            unsigned j = i;
            while (j && sorted[j - 1] > v) {
                sorted[j] = sorted[j - 1];
                --j;
            }
            sorted[j] = v;
        }
        float median = sorted[2];
        if (!filter_ready) {
            voltage = median;
            filter_ready = true;
        } else {
            float dt = fminf(elapsed * 0.001f, 0.5f);
            voltage += dt / (1.0f + dt) * (median - voltage);
        }

        value.voltage = voltage;
        value.valid = true;

        ChargeView cv = charge_det.update(true, median, voltage, motor_or_motion, ms);
        value.charge_state = cv.state;
        value.charge_basis = cv.basis;

        if (cv.just_unplugged) {
            unplug_holding = true;
            unplug_ms = ms;
            rest = false;
            stable = false;
            warning_pending = false;
        }

        // Charging path: compensate IR step, allow percent to rise up to 0.2 %/s, never drop.
        if (cv.state == CHG_CHARGING) {
            unplug_holding = false;
            value.held = false;
            value.percent_state = BAT_STATE_CHARGING;
            float target = (cv.basis == CHG_BASIS_FULL)
                ? 100.0f
                : percentAt(voltage - cv.delta_v_step);
            value.target_percent = target;
            if (!value.soc_valid) {
                value.percent = target;
                value.soc_valid = true;
            } else if (target > value.percent) {
                float step = 0.2f * fminf(elapsed * 0.001f, 0.5f);
                value.percent += fminf(step, target - value.percent);
            }
            value.soc_ms = ms;
            updateWarning(target, ms);
            return;
        }

        if (motor_or_motion) {
            rest = false;
            stable = false;
            warning_pending = false;
            value.percent_state = value.soc_valid ? BAT_STATE_HELD : BAT_STATE_SETTLING;
            return;
        }

        // Post-unplug 60 s hold to let surface charge relax before re-anchoring OCV.
        if (unplug_holding) {
            if ((uint32_t)(ms - unplug_ms) < UNPLUG_HOLD_MS) {
                value.percent_state = value.soc_valid ? BAT_STATE_HELD : BAT_STATE_SETTLING;
                return;
            }
            unplug_holding = false;
            rest = false;
            stable = false;
        }

        if (!rest) {
            rest = true;
            rest_ms = ms;
            stable = false;
        }
        if (!stable) {
            stable = true;
            stable_ms = ms;
            stable_low = stable_high = voltage;
        }
        stable_low = fminf(stable_low, voltage);
        stable_high = fmaxf(stable_high, voltage);
        if (stable_high - stable_low > STABLE_BAND_V) {
            stable_ms = ms;
            stable_low = stable_high = voltage;
            warning_pending = false;
        }
        if ((uint32_t)(ms - rest_ms) < REST_MS || (uint32_t)(ms - stable_ms) < STABLE_MS) {
            value.percent_state = value.soc_valid ? BAT_STATE_HELD : BAT_STATE_SETTLING;
            return;
        }

        value.held = false;
        value.percent_state = BAT_STATE_LIVE;
        float target = percentAt(voltage);
        value.target_percent = target;
        if (!value.soc_valid) {
            value.percent = target;
            value.soc_valid = true;
        } else {
            // One percentage point per 5 seconds, only with qualified rest data.
            float step = 0.2f * fminf(elapsed * 0.001f, 0.5f);
            value.percent += fmaxf(-step, fminf(step, target - value.percent));
        }
        value.soc_ms = ms;
        updateWarning(target, ms);
    }

    BatteryView snapshot(uint32_t ms) const {
        BatteryView result = value;
        if (!battery_sample_fresh(ms, value.sample_ms)) {
            result.valid = false;
            result.percent_state = BAT_STATE_UNKNOWN;
        }
        return result;
    }
};
