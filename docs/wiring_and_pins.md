# Wiring Diagram & ESP32 Pin Map

## ESP32 Pin Map (matches `firmware/src/main.cpp`)

| ESP32 GPIO | Direction | Connected To | Notes |
|---|---|---|---|
| `GPIO 34` | Input | `S1` IR Break-Beam (Camera) | Input-only pin; use 10kΩ pull-up to 3.3V |
| `GPIO 35` | Input | `S2` IR Break-Beam (Pre-Rejector) | Input-only pin; use 10kΩ pull-up to 3.3V |
| `GPIO 25` | Output (PWM) | Motor Driver `ENA` | Belt speed PWM |
| `GPIO 26` | Output | Motor Driver `IN1` | Belt direction |
| `GPIO 27` | Output | Motor Driver `IN2` | Belt direction |
| `GPIO 18` | Output (PWM) | Rejector Servo Signal | 50 Hz servo PWM |
| `GPIO 2` | Output | Status LED | Built-in LED |
| `GND` | Ground | Common Ground | Tied to 12V/5V PSU GND |

## Power & Safety Wiring
```text
[12V 5A PSU +] ──▶ [Physical E-Stop (NC)] ──┬──▶ [Motor Driver VCC] ──▶ [12V DC Motor] (with 1N5819 flyback)
                                            └──▶ [5V 3A Buck] ──▶ [Servo VCC]
[12V 5A PSU -] ──────────────────────────────────────────────────▶ [Common GND] ◀── [ESP32 GND]
[Host PC USB]  ──────────────────────────────────────────────────▶ [ESP32 USB]
```
- **E-Stop:** Normally-Closed (NC) mushroom switch cuts actuator power directly in hardware without software.
- **Flyback Protection:** Place 1N5819 / 1N4007 diodes across inductive motor/solenoid terminals.
