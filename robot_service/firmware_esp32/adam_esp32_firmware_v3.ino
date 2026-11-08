/*
 * ROBOT ADAM - ESP32 DUAL MOTOR CONTROLLER & TELEMETRY FIRMWARE v3
 * Hardware: Bo mạch ESP32 NodeMCU (WROOM-32)
 * Giao tiếp: Hardware UART2 (RX2=16, TX2=17) @ 460800 baud
 * Đồng bộ: 50Hz chu kỳ Telemetry ($T) & Điều khiển vận tốc khép kín ($VEL)
 * Tác giả: Nhóm Nghiên Cứu Robot ADAM - ĐATN IUH
 */

#include <Arduino.h>
#include <Wire.h>
#include "driver/pcnt.h"

// ============================================================================
// 1. ĐỊNH NGHĨA CHÂN PHẦN CỨNG (PIN CONFIGURATION)
// ============================================================================
// Giao tiếp UART2 với Raspberry Pi 5
#define UART2_RX_PIN        16
#define UART2_TX_PIN        17
#define UART_BAUD_RATE      460800

// Động cơ Trái (Motor Left)
#define MOTOR_L_PWM_PIN     25
#define MOTOR_L_DIR_PIN     26
#define ENC_L_PIN_A         32
#define ENC_L_PIN_B         33

// Động cơ Phải (Motor Right)
#define MOTOR_R_PWM_PIN     27
#define MOTOR_R_DIR_PIN     14
#define ENC_R_PIN_A         35
#define ENC_R_PIN_B         34

// Cảm biến I2C MPU6050
#define I2C_SDA_PIN         21
#define I2C_SCL_PIN         22
#define MPU6050_ADDR        0x68

// Đo điện áp pin và E-Stop
#define BATTERY_ADC_PIN     36  // VP (ADC1_CH0)
#define ESTOP_SENSE_PIN     39  // VN (Cảm biến ngắt contactor)

// Thông số cơ khí & truyền động
#define WHEEL_RADIUS_M      0.065   // Bán kính bánh xe 65mm
#define TICKS_PER_REV       1320.0  // Số xung encoder trên 1 vòng quay bánh xe
#define PID_LOOP_HZ         50      // Tần số vòng lặp điều khiển 50Hz
#define WATCHDOG_TIMEOUT_MS 200     // Ngắt khẩn cấp sau 200ms không có lệnh

// ============================================================================
// 2. BIẾN TRẠNG THÁI TOÀN CỤC (GLOBAL STATE)
// ============================================================================
volatile int64_t enc_left_accum = 0;
volatile int64_t enc_right_accum = 0;

float target_w_left = 0.0f;    // rad/s
float target_w_right = 0.0f;   // rad/s
float actual_w_left = 0.0f;    // rad/s
float actual_w_right = 0.0f;   // rad/s

// Thông số PID vận tốc
float Kp_l = 45.0f, Ki_l = 8.0f, Kd_l = 0.5f;
float Kp_r = 45.0f, Ki_r = 8.0f, Kd_r = 0.5f;

float integral_l = 0.0f, prev_error_l = 0.0f;
float integral_r = 0.0f, prev_error_r = 0.0f;

unsigned long last_cmd_time_ms = 0;
unsigned long last_telemetry_time_ms = 0;
uint8_t status_flags = 0; // Bit 0: Estop, Bit 1: Watchdog, Bit 2: MPU OK, Bit 3: Fault

// Dữ liệu IMU MPU6050
float gyro_z_rad_s = 0.0f;
float accel_x_mps2 = 0.0f;
float accel_y_mps2 = 0.0f;

// ============================================================================
// 3. HÀM TÍNH CRC16-CCITT
// ============================================================================
uint16_t calculate_crc16(const uint8_t *data, size_t len) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int j = 0; j < 8; j++) {
            if (crc & 0x8000) {
                crc = (crc << 1) ^ 0x1021;
            } else {
                crc <<= 1;
            }
        }
    }
    return crc;
}

// ============================================================================
// 4. KHỞI TẠO BỘ ĐẾM XUNG PHẦN CỨNG PCNT (HARDWARE ENCODER)
// ============================================================================
void init_pcnt_encoders() {
    pcnt_config_t pcnt_config_l = {
        .pulse_gpio_num = ENC_L_PIN_A,
        .ctrl_gpio_num = ENC_L_PIN_B,
        .lctrl_mode = PCNT_MODE_REVERSE,
        .hctrl_mode = PCNT_MODE_KEEP,
        .pos_mode = PCNT_COUNT_INC,
        .neg_mode = PCNT_COUNT_DEC,
        .counter_h_lim = 32767,
        .counter_l_lim = -32767,
        .unit = PCNT_UNIT_0,
        .channel = PCNT_CHANNEL_0,
    };
    pcnt_unit_config(&pcnt_config_l);
    pcnt_counter_pause(PCNT_UNIT_0);
    pcnt_counter_clear(PCNT_UNIT_0);
    pcnt_counter_resume(PCNT_UNIT_0);

    pcnt_config_t pcnt_config_r = {
        .pulse_gpio_num = ENC_R_PIN_A,
        .ctrl_gpio_num = ENC_R_PIN_B,
        .lctrl_mode = PCNT_MODE_REVERSE,
        .hctrl_mode = PCNT_MODE_KEEP,
        .pos_mode = PCNT_COUNT_INC,
        .neg_mode = PCNT_COUNT_DEC,
        .counter_h_lim = 32767,
        .counter_l_lim = -32767,
        .unit = PCNT_UNIT_1,
        .channel = PCNT_CHANNEL_0,
    };
    pcnt_unit_config(&pcnt_config_r);
    pcnt_counter_pause(PCNT_UNIT_1);
    pcnt_counter_clear(PCNT_UNIT_1);
    pcnt_counter_resume(PCNT_UNIT_1);
}

void read_and_update_encoders(float dt) {
    int16_t count_l = 0;
    int16_t count_r = 0;
    pcnt_get_counter_value(PCNT_UNIT_0, &count_l);
    pcnt_get_counter_value(PCNT_UNIT_1, &count_r);
    pcnt_counter_clear(PCNT_UNIT_0);
    pcnt_counter_clear(PCNT_UNIT_1);

    enc_left_accum += count_l;
    enc_right_accum += count_r;

    // Vận tốc góc thực tế (rad/s)
    actual_w_left = (count_l / TICKS_PER_REV) * 2.0f * PI / dt;
    actual_w_right = (count_r / TICKS_PER_REV) * 2.0f * PI / dt;
}

// ============================================================================
// 5. ĐIỀU KHIỂN ĐỘNG CƠ & VÒNG LẶP PID ANTI-WINDUP
// ============================================================================
void init_motors() {
    pinMode(MOTOR_L_DIR_PIN, OUTPUT);
    pinMode(MOTOR_R_DIR_PIN, OUTPUT);

    ledcAttachChannel(MOTOR_L_PWM_PIN, 20000, 8, 0); // 20kHz, 8-bit (0-255)
    ledcAttachChannel(MOTOR_R_PWM_PIN, 20000, 8, 1);
}

void set_motor_pwm(int pwm_l, int pwm_r) {
    // Trái
    if (pwm_l >= 0) {
        digitalWrite(MOTOR_L_DIR_PIN, HIGH);
        ledcWrite(MOTOR_L_PWM_PIN, constrain(pwm_l, 0, 255));
    } else {
        digitalWrite(MOTOR_L_DIR_PIN, LOW);
        ledcWrite(MOTOR_L_PWM_PIN, constrain(-pwm_l, 0, 255));
    }
    // Phải
    if (pwm_r >= 0) {
        digitalWrite(MOTOR_R_DIR_PIN, HIGH);
        ledcWrite(MOTOR_R_PWM_PIN, constrain(pwm_r, 0, 255));
    } else {
        digitalWrite(MOTOR_R_DIR_PIN, LOW);
        ledcWrite(MOTOR_R_PWM_PIN, constrain(-pwm_r, 0, 255));
    }
}

void compute_pid_control(float dt) {
    // Sai số vận tốc góc
    float error_l = target_w_left - actual_w_left;
    float error_r = target_w_right - actual_w_right;

    // Tích phân với Anti-Windup clamp
    integral_l = constrain(integral_l + error_l * dt, -50.0f, 50.0f);
    integral_r = constrain(integral_r + error_r * dt, -50.0f, 50.0f);

    // Vi phân
    float deriv_l = (error_l - prev_error_l) / dt;
    float deriv_r = (error_r - prev_error_r) / dt;
    prev_error_l = error_l;
    prev_error_r = error_r;

    // Tín hiệu điều khiển
    int pwm_l = (int)(Kp_l * error_l + Ki_l * integral_l + Kd_l * deriv_l);
    int pwm_r = (int)(Kp_r * error_r + Ki_r * integral_r + Kd_r * deriv_r);

    // Bù deadband ma sát tĩnh nếu có lệnh nhưng pwm quá nhỏ
    if (target_w_left != 0.0f && abs(pwm_l) < 25) {
        pwm_l = (pwm_l >= 0) ? 25 : -25;
    }
    if (target_w_right != 0.0f && abs(pwm_r) < 25) {
        pwm_r = (pwm_r >= 0) ? 25 : -25;
    }

    // Nếu lệnh dừng hoàn toàn
    if (abs(target_w_left) < 0.01f && abs(target_w_right) < 0.01f) {
        pwm_l = 0;
        pwm_r = 0;
        integral_l = 0.0f;
        integral_r = 0.0f;
    }

    set_motor_pwm(pwm_l, pwm_r);
}

// ============================================================================
// 6. KHỞI TẠO VÀ ĐỌC CẢM BIẾN MPU6050
// ============================================================================
void init_mpu6050() {
    Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN, 400000);
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x6B); // Thanh ghi quản lý nguồn PWR_MGMT_1
    Wire.write(0x00); // Đánh thức cảm biến
    if (Wire.endTransmission() == 0) {
        status_flags |= 0x04; // Bit 2: MPU OK
    } else {
        status_flags &= ~0x04;
    }
}

void read_mpu6050() {
    if (!(status_flags & 0x04)) return;

    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x3B); // Đọc từ ACCEL_XOUT_H
    if (Wire.endTransmission(false) != 0) return;

    Wire.requestFrom(MPU6050_ADDR, 14, true);
    if (Wire.available() >= 14) {
        int16_t raw_ax = (Wire.read() << 8) | Wire.read();
        int16_t raw_ay = (Wire.read() << 8) | Wire.read();
        Wire.read(); Wire.read(); // Bỏ qua AZ
        Wire.read(); Wire.read(); // Bỏ qua Temp
        Wire.read(); Wire.read(); // Bỏ qua GX, GY
        int16_t raw_gz = (Wire.read() << 8) | Wire.read();

        // Đổi sang m/s^2 và rad/s
        accel_x_mps2 = (raw_ax / 16384.0f) * 9.80665f;
        accel_y_mps2 = (raw_ay / 16384.0f) * 9.80665f;
        gyro_z_rad_s = (raw_gz / 131.0f) * (PI / 180.0f);
    }
}

// ============================================================================
// 7. XỬ LÝ GÓI TIN UART PROTOCOL v3
// ============================================================================
void process_incoming_serial() {
    static char buffer[64];
    static size_t buf_idx = 0;

    while (Serial2.available() > 0) {
        char c = (char)Serial2.read();
        if (c == '\n') {
            buffer[buf_idx] = '\0';
            if (buf_idx > 8 && strncmp(buffer, "$VEL,", 5) == 0) {
                // Tách trường: $VEL,<w_l>,<w_r>,<crc>
                char *last_comma = strrchr(buffer, ',');
                if (last_comma != NULL) {
                    uint16_t received_crc = (uint16_t)strtol(last_comma + 1, NULL, 16);
                    size_t data_len = last_comma - buffer;
                    uint16_t expected_crc = calculate_crc16((const uint8_t *)buffer, data_len);

                    if (received_crc == expected_crc) {
                        float wl = 0.0f, wr = 0.0f;
                        if (sscanf(buffer, "$VEL,%f,%f", &wl, &wr) == 2) {
                            target_w_left = wl;
                            target_w_right = wr;
                            last_cmd_time_ms = millis();
                            status_flags &= ~0x02; // Xóa cờ watchdog
                        }
                    }
                }
            }
            buf_idx = 0;
        } else if (c != '\r') {
            if (buf_idx < sizeof(buffer) - 1) {
                buffer[buf_idx++] = c;
            } else {
                buf_idx = 0; // Tràn bộ đệm
            }
        }
    }
}

void send_telemetry_packet() {
    uint32_t v_bat_mv = (uint32_t)(analogRead(BATTERY_ADC_PIN) * (3300.0f / 4095.0f) * 4.0f); // Phân áp 1:4

    char payload[128];
    int len = snprintf(payload, sizeof(payload),
        "$T,%lld,%lld,%.4f,%.3f,%.3f,%u,%02X",
        (long long)enc_left_accum, (long long)enc_right_accum,
        gyro_z_rad_s, accel_x_mps2, accel_y_mps2,
        v_bat_mv, status_flags);

    if (len > 0 && len < (int)sizeof(payload) - 8) {
        uint16_t crc = calculate_crc16((const uint8_t *)payload, len);
        char packet[144];
        snprintf(packet, sizeof(packet), "%s,%04X\n", payload, crc);
        Serial2.print(packet);
    }
}

// ============================================================================
// 8. SETUP & MAIN LOOP (CHẠY ĐỒNG BỘ 50HZ)
// ============================================================================
void setup() {
    Serial.begin(115200); // Debug qua cổng USB nếu cần
    Serial2.begin(UART_BAUD_RATE, SERIAL_8N1, UART2_RX_PIN, UART2_TX_PIN);

    init_pcnt_encoders();
    init_motors();
    init_mpu6050();

    last_cmd_time_ms = millis();
    last_telemetry_time_ms = millis();
    Serial.println("Robot ADAM ESP32 Motor Firmware v3 Ready.");
}

void loop() {
    unsigned long now = millis();

    // 1. Nhận và giải mã lệnh từ Pi 5
    process_incoming_serial();

    // 2. Kiểm tra Watchdog (200ms)
    if (now - last_cmd_time_ms > WATCHDOG_TIMEOUT_MS) {
        target_w_left = 0.0f;
        target_w_right = 0.0f;
        status_flags |= 0x02; // Bit 1: Watchdog Triggered
    }

    // 3. Chu kỳ điều khiển và phát Telemetry (50Hz = 20ms)
    if (now - last_telemetry_time_ms >= 20) {
        float dt = (now - last_telemetry_time_ms) / 1000.0f;
        last_telemetry_time_ms = now;

        read_and_update_encoders(dt);
        read_mpu6050();
        compute_pid_control(dt);
        send_telemetry_packet();
    }
}
