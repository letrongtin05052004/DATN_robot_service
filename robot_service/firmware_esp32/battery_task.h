#pragma once
#include <driver/adc.h>
#include <esp_adc_cal.h>
#include "battery_estimator.h"

enum BatteryAdcStatusCode : uint8_t {
    BAT_ADC_STARTING = 0,
    BAT_ADC_OK = 1,
    BAT_ADC_WARMING_UP = 2,
    BAT_ADC_NO_VOLTAGE = 3,
    BAT_ADC_ERROR = 4,
    BAT_ADC_SATURATED = 5,
    BAT_ADC_INPUT_LOW = 6,
    BAT_ADC_INPUT_HIGH = 7
};

struct BatteryTelemetry {
    BatteryView view;
    int adc_raw = -1;
    uint32_t adc_mv = 0;
    uint8_t adc_status_code = BAT_ADC_STARTING;
    const char *adc_status = "starting";
    bool adc_efuse = false;
};

static portMUX_TYPE battery_mux = portMUX_INITIALIZER_UNLOCKED;
static BatteryView battery_shared;
static esp_adc_cal_value_t battery_cal_source = ESP_ADC_CAL_VAL_DEFAULT_VREF;
static int battery_adc_raw = -1;
static uint32_t battery_adc_mv = 0;
static uint8_t battery_adc_status_code = BAT_ADC_STARTING;
static const char *battery_adc_status = "starting";

static inline uint8_t battery_pack_flags(const BatteryView &v) {
    uint8_t flags = 0;
    if (v.valid) flags |= 0x01;
    if (v.valid && v.soc_valid) flags |= 0x02;
    // bits 2..3 reserved for hardware CHG_DET (0 in software-only mode)
    flags |= (uint8_t)(((uint8_t)v.charge_state & 0x03) << 4);
    flags |= (uint8_t)(((uint8_t)v.charge_basis & 0x03) << 6);
    return flags;
}

static BatteryTelemetry battery_telemetry_snapshot(uint32_t ms) {
    BatteryTelemetry t;
    portENTER_CRITICAL(&battery_mux);
    t.view = battery_shared;
    t.adc_raw = battery_adc_raw;
    t.adc_mv = battery_adc_mv;
    t.adc_status_code = battery_adc_status_code;
    t.adc_status = battery_adc_status;
    t.adc_efuse = (battery_cal_source != ESP_ADC_CAL_VAL_DEFAULT_VREF);
    portEXIT_CRITICAL(&battery_mux);
    if (!battery_sample_fresh(ms, t.view.sample_ms)) {
        t.view.valid = false;
        t.view.percent_state = BAT_STATE_UNKNOWN;
    }
    return t;
}

static void battery_task(void *) {
    BatteryEstimator estimator;
    esp_adc_cal_characteristics_t cal = {};
    adc1_config_width(ADC_WIDTH_BIT_12);
    adc1_config_channel_atten(ADC1_CHANNEL_4, ADC_ATTEN_DB_11); // GPIO32 / ADC1: Wi-Fi compatible.
    auto source = esp_adc_cal_characterize(ADC_UNIT_1, ADC_ATTEN_DB_11, ADC_WIDTH_BIT_12, 1100, &cal);
    portENTER_CRITICAL(&battery_mux);
    battery_cal_source = source;
    portEXIT_CRITICAL(&battery_mux);

    TickType_t wake = xTaskGetTickCount();
    for (;;) {
        uint32_t ms = millis();
        portENTER_CRITICAL(&output_mux);
        bool loaded = d2_running(ctrl) || ctrl.outputs || !d2_stationary(ctrl, ms);
        portEXIT_CRITICAL(&output_mux);

        // ADC conversion and filtering are outside every motor critical section.
        int raw = adc1_get_raw(ADC1_CHANNEL_4);
        uint32_t millivolts = raw < 0 ? 0 : esp_adc_cal_raw_to_voltage(raw, &cal);
        float mv = (raw <= 0 || raw >= 4095) ? NAN : (float)millivolts;
        estimator.update(mv, loaded, ms);
        auto v = estimator.snapshot(ms);

        uint8_t code = BAT_ADC_WARMING_UP;
        const char *reason = "warming_up";
        if (raw < 0) { code = BAT_ADC_ERROR; reason = "adc_error"; }
        else if (raw == 0) { code = BAT_ADC_NO_VOLTAGE; reason = "no_voltage"; }
        else if (raw >= 4095) { code = BAT_ADC_SATURATED; reason = "adc_saturated"; }
        else if (millivolts < (uint32_t)battery_config::ADC_MIN_MV) { code = BAT_ADC_INPUT_LOW; reason = "input_low"; }
        else if (millivolts > (uint32_t)battery_config::ADC_MAX_MV) { code = BAT_ADC_INPUT_HIGH; reason = "input_high"; }
        else if (v.valid) { code = BAT_ADC_OK; reason = "ok"; }

        portENTER_CRITICAL(&battery_mux);
        battery_shared = v;
        battery_adc_raw = raw;
        battery_adc_mv = millivolts;
        battery_adc_status_code = code;
        battery_adc_status = reason;
        portEXIT_CRITICAL(&battery_mux);

        vTaskDelayUntil(&wake, pdMS_TO_TICKS(50));
    }
}

static void battery_setup() {
    // Failure to create this optional observer leaves battery data unknown.
    xTaskCreatePinnedToCore(battery_task, "battery_adc", 4096, nullptr, 1, nullptr, 0);
}
