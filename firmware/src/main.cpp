#include <Arduino.h>
#include <ESP32Servo.h>

// Pin Map (matches docs/wiring_and_pins.md)
constexpr int PIN_S1_IR = 34;         // Input-only, external 10k pull-up
constexpr int PIN_S2_IR = 35;         // Input-only, external 10k pull-up
constexpr int PIN_MOTOR_PWM = 25;     // Motor driver ENA / PWM
constexpr int PIN_MOTOR_IN1 = 26;     // Motor driver IN1
constexpr int PIN_MOTOR_IN2 = 27;     // Motor driver IN2
constexpr int PIN_SERVO_REJECT = 18;  // Rejector servo signal
constexpr int PIN_STATUS_LED = 2;     // Built-in LED

constexpr uint32_t HEARTBEAT_TIMEOUT_MS = 500;
constexpr float BELT_SPEED_CM_S = 5.0f;
constexpr float S2_TO_REJECTOR_CM = 8.0f;
constexpr uint32_t REJECTOR_LEAD_MS = 40;
constexpr size_t FIFO_CAP = 32;

enum Verdict : uint8_t { VERDICT_PENDING = 0, VERDICT_PASS = 1, VERDICT_REJECT = 2 };

struct TrackedItem {
    uint32_t item_id;
    uint32_t t_s1_ms;
    uint32_t t_s2_ms;
    Verdict verdict;
    bool at_s2;
    bool active;
};

TrackedItem fifo[FIFO_CAP];
size_t fifo_head = 0;
size_t fifo_tail = 0;
size_t fifo_count = 0;

Servo rejector;
uint32_t next_item_id = 1;
uint32_t last_heartbeat_ms = 0;
bool belt_running = true;
bool s1_prev = HIGH;
bool s2_prev = HIGH;
uint32_t rejector_active_until_ms = 0;

void stopBelt(const char* reason) {
    belt_running = false;
    analogWrite(PIN_MOTOR_PWM, 0);
    digitalWrite(PIN_MOTOR_IN1, LOW);
    digitalWrite(PIN_MOTOR_IN2, LOW);
    digitalWrite(PIN_STATUS_LED, LOW);
    Serial.printf("{\"v\":1,\"t\":\"FAULT\",\"seq\":0,\"id\":0,\"p\":{\"reason\":\"%s\"}}\n", reason);
}

void startBelt() {
    belt_running = true;
    digitalWrite(PIN_MOTOR_IN1, HIGH);
    digitalWrite(PIN_MOTOR_IN2, LOW);
    analogWrite(PIN_MOTOR_PWM, 180);
    digitalWrite(PIN_STATUS_LED, HIGH);
}

void setup() {
    Serial.begin(115200);
    pinMode(PIN_S1_IR, INPUT);
    pinMode(PIN_S2_IR, INPUT);
    pinMode(PIN_MOTOR_PWM, OUTPUT);
    pinMode(PIN_MOTOR_IN1, OUTPUT);
    pinMode(PIN_MOTOR_IN2, OUTPUT);
    pinMode(PIN_STATUS_LED, OUTPUT);

    rejector.attach(PIN_SERVO_REJECT);
    rejector.write(0);
    last_heartbeat_ms = millis();
    startBelt();
}

void loop() {
    uint32_t now = millis();

    // 1. Watchdog: stop belt if host heartbeat lost
    if (belt_running && (now - last_heartbeat_ms > HEARTBEAT_TIMEOUT_MS)) {
        stopBelt("HEARTBEAT_TIMEOUT");
    }

    // 2. Non-blocking servo return
    if (rejector_active_until_ms > 0 && now >= rejector_active_until_ms) {
        rejector.write(0);
        rejector_active_until_ms = 0;
    }

    // 3. Sensor S1 rising-edge (active LOW break-beam)
    bool s1_cur = digitalRead(PIN_S1_IR);
    if (belt_running && s1_prev == HIGH && s1_cur == LOW) {
        if (fifo_count < FIFO_CAP) {
            uint32_t id = next_item_id++;
            fifo[fifo_tail] = {id, now, 0, VERDICT_PENDING, false, true};
            fifo_tail = (fifo_tail + 1) % FIFO_CAP;
            fifo_count++;
            Serial.printf("{\"v\":1,\"t\":\"ITEM_TRIGGER\",\"seq\":%lu,\"id\":%lu,\"p\":{}}\n", id, id);
        } else {
            stopBelt("FIFO_OVERFLOW");
        }
    }
    s1_prev = s1_cur;

    // 4. Sensor S2 rising-edge
    bool s2_cur = digitalRead(PIN_S2_IR);
    if (belt_running && s2_prev == HIGH && s2_cur == LOW) {
        if (fifo_count == 0) {
            stopBelt("ITEM_COUNT_MISMATCH_S2");
        } else {
            TrackedItem& front = fifo[fifo_head];
            front.at_s2 = true;
            front.t_s2_ms = now;
            if (front.verdict == VERDICT_PENDING) {
                front.verdict = VERDICT_REJECT;  // Fail-closed
            }
        }
    }
    s2_prev = s2_cur;

    // 5. Fire rejector when front item reaches rejector offset
    if (belt_running && fifo_count > 0 && fifo[fifo_head].at_s2) {
        uint32_t travel_ms = (uint32_t)((S2_TO_REJECTOR_CM / BELT_SPEED_CM_S) * 1000.0f);
        uint32_t fire_at = fifo[fifo_head].t_s2_ms + (travel_ms > REJECTOR_LEAD_MS ? travel_ms - REJECTOR_LEAD_MS : 0);
        if (now >= fire_at) {
            if (fifo[fifo_head].verdict == VERDICT_REJECT) {
                rejector.write(90);
                rejector_active_until_ms = now + 250;
            }
            fifo_head = (fifo_head + 1) % FIFO_CAP;
            fifo_count--;
        }
    }

    // 6. Parse incoming serial commands (HEARTBEAT / VERDICT)
    if (Serial.available()) {
        String line = Serial.readStringUntil('\n');
        if (line.indexOf("HEARTBEAT") >= 0) {
            last_heartbeat_ms = now;
        } else if (line.indexOf("VERDICT") >= 0) {
            // Simple ID & verdict extraction; full CRC16 verified on host
            int id_idx = line.indexOf("\"id\":");
            if (id_idx >= 0) {
                uint32_t id = (uint32_t)line.substring(id_idx + 5).toInt();
                Verdict v = (line.indexOf("PASS") >= 0) ? VERDICT_PASS : VERDICT_REJECT;
                for (size_t i = 0; i < fifo_count; i++) {
                    size_t idx = (fifo_head + i) % FIFO_CAP;
                    if (fifo[idx].item_id == id) {
                        fifo[idx].verdict = v;
                        break;
                    }
                }
            }
        }
    }
}
