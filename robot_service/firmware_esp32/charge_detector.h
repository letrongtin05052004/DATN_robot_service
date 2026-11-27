#pragma once
#include <stdint.h>
#include <math.h>
#include "firmware_config.h"

enum ChargeState : uint8_t {
    CHG_UNKNOWN = 0,
    CHG_NOT_CHARGING = 1,
    CHG_CHARGING = 2
};

enum ChargeBasis : uint8_t {
    CHG_BASIS_NONE = 0,
    CHG_BASIS_STEP = 1,
    CHG_BASIS_SLOPE = 2,
    CHG_BASIS_FULL = 3
};

struct ChargeView {
    ChargeState state = CHG_UNKNOWN;
    ChargeBasis basis = CHG_BASIS_NONE;
    float delta_v_step = 0.0f;
    bool just_unplugged = false;
};

// Software-only heuristic charge detector for 24.2 V 6S pack with Pi 5 baseline load.
// Noise-robust design:
//  - Averages all V_fast samples into 250 ms buckets (28 buckets = 7.0 s history).
//  - Compares recent [0, 1 s] bucket mean vs baseline [3, 5 s] bucket mean (2 s gap catches soft-start ramps).
//  - Uses bucket standard deviation (not raw single-sample p-p) for baseline & 3 s hold stability.
//  - Tolerates transient invalid ADC samples up to STALE_MS without wiping CHARGING state.
class ChargeDetector {
    static constexpr unsigned FAST_BUF_LEN = 28;   // 250 ms buckets -> 7.0 s history
    static constexpr uint32_t FAST_STEP_MS = 250u;
    static constexpr unsigned SLOPE_BUF_LEN = 64;  // 10 s buckets -> 10.6 min history
    static constexpr uint32_t SLOPE_STEP_MS = 10000u;

    struct Sample {
        uint32_t ms = 0;
        float v = 0.0f;
    };

    // Accumulator for current 250 ms fast bucket
    float cur_fast_sum = 0.0f;
    unsigned cur_fast_n = 0;
    uint32_t cur_fast_start_ms = 0;

    Sample fast_buf[FAST_BUF_LEN] = {};
    unsigned fast_head = 0, fast_count = 0;

    Sample slope_buf[SLOPE_BUF_LEN] = {};
    unsigned slope_head = 0, slope_count = 0;
    uint32_t last_slope_ms = 0;

    ChargeState state = CHG_UNKNOWN;
    ChargeBasis basis = CHG_BASIS_NONE;
    float delta_v_step = 0.0f;
    float peak_v = 0.0f;

    bool resting = false;
    uint32_t rest_start_ms = 0;
    uint32_t charging_start_ms = 0;
    bool full_candidate = false;
    uint32_t full_start_ms = 0;
    bool float_enter_candidate = false;
    uint32_t float_enter_start_ms = 0;
    bool float_exit_candidate = false;
    uint32_t float_exit_start_ms = 0;

    bool has_valid_ts = false;
    uint32_t last_valid_ms = 0;

    // Pending step-up / step-down confirmation (evaluated on 250 ms bucket means)
    int8_t pending_dir = 0; // +1 step-up, -1 step-down, 0 none
    uint32_t pending_start_ms = 0;
    float pending_base_v = 0.0f;
    float pending_sum = 0.0f;
    float pending_sum_sq = 0.0f;
    unsigned pending_n = 0;
    uint32_t pending_last_bucket_ms = 0;

    void resetHistory() {
        cur_fast_sum = 0.0f;
        cur_fast_n = 0;
        cur_fast_start_ms = 0;
        fast_head = fast_count = 0;
        slope_head = slope_count = 0;
        last_slope_ms = 0;
        pending_dir = 0;
        pending_n = 0;
        full_candidate = false;
        float_enter_candidate = false;
        float_exit_candidate = false;
    }

    // Accumulate into 250 ms averaged bucket; returns true and sets out_bucket when a bucket closes.
    bool pushFastSample(uint32_t ms, float v, float &out_bucket) {
        if (cur_fast_n == 0) {
            cur_fast_start_ms = ms;
            cur_fast_sum = v;
            cur_fast_n = 1;
            return false;
        }
        cur_fast_sum += v;
        ++cur_fast_n;
        if ((uint32_t)(ms - cur_fast_start_ms) >= FAST_STEP_MS) {
            out_bucket = cur_fast_sum / (float)cur_fast_n;
            fast_buf[fast_head].ms = ms;
            fast_buf[fast_head].v = out_bucket;
            fast_head = (fast_head + 1) % FAST_BUF_LEN;
            if (fast_count < FAST_BUF_LEN) ++fast_count;
            cur_fast_sum = 0.0f;
            cur_fast_n = 0;
            cur_fast_start_ms = ms;
            return true;
        }
        return false;
    }

    void pushSlope(uint32_t ms, float v) {
        if (slope_count == 0 || (uint32_t)(ms - last_slope_ms) >= SLOPE_STEP_MS) {
            slope_buf[slope_head].ms = ms;
            slope_buf[slope_head].v = v;
            slope_head = (slope_head + 1) % SLOPE_BUF_LEN;
            if (slope_count < SLOPE_BUF_LEN) ++slope_count;
            last_slope_ms = ms;
        }
    }

    // Mean and standard deviation of 250 ms averaged buckets with age in [min_age_ms, max_age_ms].
    bool fastWindowStats(uint32_t now_ms, uint32_t min_age_ms, uint32_t max_age_ms,
                         float &out_mean, float &out_std, unsigned &out_n) const {
        double sum = 0.0, sum_sq = 0.0;
        unsigned n = 0;
        for (unsigned i = 0; i < fast_count; ++i) {
            const Sample &s = fast_buf[i];
            uint32_t age = (uint32_t)(now_ms - s.ms);
            if (age >= min_age_ms && age <= max_age_ms) {
                sum += (double)s.v;
                sum_sq += (double)s.v * (double)s.v;
                ++n;
            }
        }
        out_n = n;
        if (n < 3) return false;
        double mean = sum / (double)n;
        double var = fmax(0.0, sum_sq / (double)n - mean * mean);
        out_mean = (float)mean;
        out_std = (float)sqrt(var);
        return true;
    }

    // Linear regression slope (mV/min) of slope_buf samples with age in [min_age_ms, max_age_ms].
    bool slopeWindowMvPerMin(uint32_t now_ms, uint32_t min_age_ms, uint32_t max_age_ms, float &out_slope) const {
        double sum_t = 0.0, sum_v = 0.0, sum_tt = 0.0, sum_tv = 0.0;
        unsigned n = 0;
        uint32_t t_origin = now_ms - max_age_ms;
        for (unsigned i = 0; i < slope_count; ++i) {
            const Sample &s = slope_buf[i];
            uint32_t age = (uint32_t)(now_ms - s.ms);
            if (age >= min_age_ms && age <= max_age_ms) {
                double t_min = (double)(int32_t)(s.ms - t_origin) / 60000.0;
                double v_mv = (double)s.v * 1000.0;
                sum_t += t_min;
                sum_v += v_mv;
                sum_tt += t_min * t_min;
                sum_tv += t_min * v_mv;
                ++n;
            }
        }
        if (n < 6) return false;
        double denom = (double)n * sum_tt - sum_t * sum_t;
        if (denom <= 1e-9) return false;
        out_slope = (float)(((double)n * sum_tv - sum_t * sum_v) / denom);
        return isfinite(out_slope);
    }

public:
    void reset() {
        resetHistory();
        state = CHG_UNKNOWN;
        basis = CHG_BASIS_NONE;
        delta_v_step = 0.0f;
        peak_v = 0.0f;
        resting = false;
        rest_start_ms = 0;
        charging_start_ms = 0;
        has_valid_ts = false;
        last_valid_ms = 0;
    }

    ChargeView update(bool valid, float v_fast, float v_s, bool loaded, uint32_t ms) {
        using namespace charge_config;
        ChargeView out;
        out.state = state;
        out.basis = basis;
        out.delta_v_step = delta_v_step;
        out.just_unplugged = false;

        if (!valid || !isfinite(v_fast) || !isfinite(v_s)) {
            // Tolerate brief single-sample ADC glitches up to STALE_MS without wiping CHARGING.
            if (!has_valid_ts || (uint32_t)(ms - last_valid_ms) > battery_config::STALE_MS) {
                resting = false;
                resetHistory();
                if (state == CHG_CHARGING) {
                    state = CHG_UNKNOWN;
                    basis = CHG_BASIS_NONE;
                    delta_v_step = 0.0f;
                }
            }
            out.state = state;
            out.basis = basis;
            out.delta_v_step = delta_v_step;
            return out;
        }

        has_valid_ts = true;
        last_valid_ms = ms;

        if (loaded) {
            if (state == CHG_CHARGING) {
                out.just_unplugged = true;
            }
            state = CHG_NOT_CHARGING;
            basis = CHG_BASIS_NONE;
            delta_v_step = 0.0f;
            resting = false;
            resetHistory();
            out.state = state;
            out.basis = basis;
            out.delta_v_step = 0.0f;
            return out;
        }

        if (!resting) {
            resting = true;
            rest_start_ms = ms;
            resetHistory();
        }

        float bucket_v = 0.0f;
        bool bucket_closed = pushFastSample(ms, v_fast, bucket_v);
        pushSlope(ms, v_s);

        uint32_t rest_ms = (uint32_t)(ms - rest_start_ms);

        // 1. Step-up / Step-down detection on 250 ms averaged buckets
        // Baseline [3, 5 s] vs recent [0, 1 s] leaves a 2 s transition gap for soft-start chargers.
        if (bucket_closed && rest_ms >= STEP_REST_MIN_MS) {
            if (pending_dir == 0) {
                float base_mean = 0.0f, base_std = 0.0f;
                float recent_mean = 0.0f, recent_std = 0.0f;
                unsigned n_base = 0, n_recent = 0;
                if (fastWindowStats(ms, 3000u, 5000u, base_mean, base_std, n_base) &&
                    fastWindowStats(ms, 0u, 1000u, recent_mean, recent_std, n_recent) &&
                    base_std <= STEP_HOLD_STD_V &&
                    recent_std <= STEP_HOLD_STD_V) {
                    float dv = recent_mean - base_mean;
                    float up_thresh = (base_mean >= NEAR_FULL_V) ? STEP_UP_FULL_V : STEP_UP_V;
                    float down_thresh = (base_mean >= NEAR_FULL_V) ? STEP_DOWN_FULL_V : STEP_DOWN_V;
                    if (state != CHG_CHARGING && dv >= up_thresh) {
                        pending_dir = 1;
                        pending_start_ms = ms;
                        pending_base_v = base_mean;
                        pending_sum = recent_mean;
                        pending_sum_sq = recent_mean * recent_mean;
                        pending_n = 1;
                        pending_last_bucket_ms = ms;
                    } else if (state == CHG_CHARGING && dv <= -down_thresh) {
                        pending_dir = -1;
                        pending_start_ms = ms;
                        pending_base_v = base_mean;
                        pending_sum = recent_mean;
                        pending_sum_sq = recent_mean * recent_mean;
                        pending_n = 1;
                        pending_last_bucket_ms = ms;
                    }
                }
            } else if (ms != pending_last_bucket_ms) {
                pending_last_bucket_ms = ms;
                float recent_mean = 0.0f, recent_std = 0.0f;
                unsigned n_recent = 0;
                float eval_v = bucket_v;
                if (fastWindowStats(ms, 0u, 1000u, recent_mean, recent_std, n_recent)) {
                    eval_v = recent_mean;
                }
                float dv_now = eval_v - pending_base_v;
                float up_thresh = (pending_base_v >= NEAR_FULL_V) ? STEP_UP_FULL_V : STEP_UP_V;
                float down_thresh = (pending_base_v >= NEAR_FULL_V) ? STEP_DOWN_FULL_V : STEP_DOWN_V;
                bool dir_ok = (pending_dir == 1) ? (dv_now >= up_thresh) : (dv_now <= -down_thresh);
                if (!dir_ok) {
                    pending_dir = 0;
                    pending_n = 0;
                } else {
                    pending_sum += eval_v;
                    pending_sum_sq += eval_v * eval_v;
                    ++pending_n;
                    double p_mean = (double)pending_sum / (double)pending_n;
                    double p_var = fmax(0.0, (double)pending_sum_sq / (double)pending_n - p_mean * p_mean);
                    float p_std = (float)sqrt(p_var);
                    if (p_std > STEP_HOLD_STD_V) {
                        pending_dir = 0;
                        pending_n = 0;
                    } else if ((uint32_t)(ms - pending_start_ms) >= STEP_HOLD_MS) {
                        if (pending_dir == 1) {
                            state = CHG_CHARGING;
                            basis = CHG_BASIS_STEP;
                            delta_v_step = fmaxf(0.05f, (float)p_mean - pending_base_v);
                            charging_start_ms = ms;
                            peak_v = v_s;
                            full_candidate = false;
                        } else {
                            state = CHG_NOT_CHARGING;
                            basis = CHG_BASIS_NONE;
                            delta_v_step = 0.0f;
                            full_candidate = false;
                            out.just_unplugged = true;
                        }
                        pending_dir = 0;
                        pending_n = 0;
                    }
                }
            }
        }

        // 2. Slope rule (entry when not charging, after >= 10 min rest)
        float slope1 = 0.0f, slope2 = 0.0f;
        bool has_slope2 = slopeWindowMvPerMin(ms, 0u, SLOPE_WINDOW_MS, slope2);
        bool has_slope1 = slopeWindowMvPerMin(ms, SLOPE_WINDOW_MS, 2u * SLOPE_WINDOW_MS, slope1);

        if (state != CHG_CHARGING && rest_ms >= SLOPE_REST_MIN_MS && has_slope1 && has_slope2) {
            if (slope1 >= SLOPE_UP_MV_PER_MIN &&
                slope2 >= SLOPE_UP_MV_PER_MIN &&
                slope2 >= SLOPE_RATIO_MIN * slope1) {
                state = CHG_CHARGING;
                basis = CHG_BASIS_SLOPE;
                delta_v_step = DEFAULT_SLOPE_COMP_V;
                charging_start_ms = ms;
                peak_v = v_s;
                full_candidate = false;
            }
        }

        // 2b. Float/CV ceiling rule: detects charging even when already at 100% or booted plugged in.
        if (state != CHG_CHARGING) {
            if (rest_ms >= STEP_REST_MIN_MS && v_s >= FLOAT_ENTER_V) {
                if (!float_enter_candidate) {
                    float_enter_candidate = true;
                    float_enter_start_ms = ms;
                } else if ((uint32_t)(ms - float_enter_start_ms) >= FLOAT_HOLD_MS) {
                    state = CHG_CHARGING;
                    basis = CHG_BASIS_FULL;
                    delta_v_step = 0.0f;
                    charging_start_ms = ms;
                    peak_v = v_s;
                    full_candidate = false;
                    float_enter_candidate = false;
                    float_exit_candidate = false;
                }
            } else {
                float_enter_candidate = false;
            }
        }

        // 3. While CHARGING: peak tracking, FULL transition, sanity timeout, negative slope exit
        if (state == CHG_CHARGING) {
            if (v_s > peak_v) peak_v = v_s;
            uint32_t chg_ms = (uint32_t)(ms - charging_start_ms);

            if (basis != CHG_BASIS_FULL) {
                if (v_s >= (battery_config::V100_V - FULL_V_MARGIN) &&
                    has_slope2 && fabsf(slope2) < FULL_SLOPE_ABS_MV_PER_MIN) {
                    if (!full_candidate) {
                        full_candidate = true;
                        full_start_ms = ms;
                    } else if ((uint32_t)(ms - full_start_ms) >= FULL_HOLD_MS) {
                        basis = CHG_BASIS_FULL;
                        peak_v = v_s;
                    }
                } else {
                    full_candidate = false;
                }
            } else {
                if (v_s < (peak_v - FULL_DROP_V)) {
                    state = CHG_NOT_CHARGING;
                    basis = CHG_BASIS_NONE;
                    delta_v_step = 0.0f;
                    float_exit_candidate = false;
                    out.just_unplugged = true;
                } else if (v_s <= FLOAT_EXIT_V) {
                    if (!float_exit_candidate) {
                        float_exit_candidate = true;
                        float_exit_start_ms = ms;
                    } else if ((uint32_t)(ms - float_exit_start_ms) >= FLOAT_EXIT_MS) {
                        state = CHG_NOT_CHARGING;
                        basis = CHG_BASIS_NONE;
                        delta_v_step = 0.0f;
                        float_exit_candidate = false;
                        out.just_unplugged = true;
                    }
                } else {
                    float_exit_candidate = false;
                }
            }

            if (state == CHG_CHARGING && basis == CHG_BASIS_STEP && chg_ms >= STEP_SANITY_MS) {
                if (has_slope2 && slope2 < STEP_SANITY_SLOPE_MV_PER_MIN && v_s < STEP_SANITY_V_HIGH) {
                    state = CHG_UNKNOWN;
                    basis = CHG_BASIS_NONE;
                    delta_v_step = 0.0f;
                    full_candidate = false;
                }
            }

            if (state == CHG_CHARGING && chg_ms >= SLOPE_DOWN_WINDOW_MS) {
                float slope_down = 0.0f;
                if (slopeWindowMvPerMin(ms, 0u, SLOPE_DOWN_WINDOW_MS, slope_down) &&
                    slope_down <= SLOPE_DOWN_MV_PER_MIN) {
                    state = CHG_NOT_CHARGING;
                    basis = CHG_BASIS_NONE;
                    delta_v_step = 0.0f;
                    full_candidate = false;
                    out.just_unplugged = true;
                }
            }
        }

        out.state = state;
        out.basis = basis;
        out.delta_v_step = delta_v_step;
        return out;
    }
};
