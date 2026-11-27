#pragma once

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static inline uint16_t nav_crc16_ccitt(const uint8_t *data, size_t len) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int j = 0; j < 8; j++) {
            if (crc & 0x8000) {
                crc = (uint16_t)((crc << 1) ^ 0x1021);
            } else {
                crc = (uint16_t)(crc << 1);
            }
        }
    }
    return crc;
}

// Validates "<id> VEL <w1> <w2> <crc16_dec>" before in-place tokenization.
static inline bool nav_vel_crc_ok(const char *line) {
    if (!line) return false;
    const char *last_space = strrchr(line, ' ');
    if (!last_space || last_space == line || *(last_space + 1) == '\0') return false;
    // Ensure verb is VEL
    const char *first_space = strchr(line, ' ');
    if (!first_space || strncmp(first_space + 1, "VEL ", 4) != 0) return false;
    char *end = nullptr;
    unsigned long given = strtoul(last_space + 1, &end, 10);
    if (end == last_space + 1 || (*end != '\0' && *end != '\r' && *end != '\n') || given > 0xFFFFul) {
        return false;
    }
    size_t body_len = (size_t)(last_space - line);
    uint16_t expected = nav_crc16_ccitt((const uint8_t *)line, body_len);
    return (uint16_t)given == expected;
}

// Formats compact 50Hz telemetry packet:
// $T,<seq>,<enc_ms>,<c1>,<c2>,<rpm1>,<rpm2>,<gz>,<imu_valid>,<state>,<fault>,<pwm1>,<pwm2>,<CRC4HEX>
static inline int nav_format_t(
    char *out,
    size_t out_size,
    uint32_t seq,
    uint32_t enc_ms,
    int64_t c1,
    int64_t c2,
    float rpm1,
    float rpm2,
    float gz,
    bool imu_valid,
    int state,
    int fault,
    float pwm1,
    float pwm2
) {
    if (!out || out_size < 64) return -1;
    char body[144];
    int blen = snprintf(
        body,
        sizeof(body),
        "$T,%lu,%lu,%lld,%lld,%.3f,%.3f,%.5f,%d,%d,%d,%.1f,%.1f",
        (unsigned long)seq,
        (unsigned long)enc_ms,
        (long long)c1,
        (long long)c2,
        rpm1,
        rpm2,
        gz,
        imu_valid ? 1 : 0,
        state,
        fault,
        pwm1,
        pwm2
    );
    if (blen <= 0 || blen >= (int)sizeof(body)) return -1;
    uint16_t crc = nav_crc16_ccitt((const uint8_t *)body, (size_t)blen);
    int total = snprintf(out, out_size, "%s,%04X", body, (unsigned)crc);
    if (total <= 0 || total >= (int)out_size) return -1;
    return total;
}

// Formats compact 1Hz battery telemetry packet:
// $B,<seq>,<boot>,<v_mv>,<pct_x10>,<target_x10>,<warn>,<state>,<flags>,<adc_status>,<adc_mv>,<age_ms>,<CRC4HEX>
// Negative v_mv/pct_x10/target_x10 denote unknown/null values (never 0).
static inline int nav_format_b(
    char *out,
    size_t out_size,
    uint32_t seq,
    const char *boot,
    int32_t v_mv,
    int16_t pct_x10,
    int16_t target_x10,
    uint8_t warn,
    uint8_t state,
    uint8_t flags,
    uint8_t adc_status,
    uint32_t adc_mv,
    uint32_t age_ms
) {
    if (!out || out_size < 64 || !boot || !boot[0]) return -1;
    char body[144];
    int blen = snprintf(
        body,
        sizeof(body),
        "$B,%lu,%s,%ld,%d,%d,%u,%u,%u,%u,%lu,%lu",
        (unsigned long)seq,
        boot,
        (long)v_mv,
        (int)pct_x10,
        (int)target_x10,
        (unsigned)warn,
        (unsigned)state,
        (unsigned)flags,
        (unsigned)adc_status,
        (unsigned long)adc_mv,
        (unsigned long)age_ms
    );
    if (blen <= 0 || blen >= (int)sizeof(body)) return -1;
    uint16_t crc = nav_crc16_ccitt((const uint8_t *)body, (size_t)blen);
    int total = snprintf(out, out_size, "%s,%04X", body, (unsigned)crc);
    if (total <= 0 || total >= (int)out_size) return -1;
    return total;
}
