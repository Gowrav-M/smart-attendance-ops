# Hardware Integration Isolation (Phase 6)

This directory is strictly reserved for the future physical hardware integration phase (Phase 6).

## Scope & Isolation
Physical embedded hardware (ESP32 microcontrollers, MFRC522 SPI RFID readers, and wiring harnesses) is intentionally decoupled from Phase 1 through Phase 5 software development and automated testing.

## Future Specifications to be documented here in Phase 6:
1. **Microcontroller Wiring Schematics:**
   * ESP32 SPI Pin Mapping (SCK GPIO 18, MISO GPIO 19, MOSI GPIO 23, SS/SDA GPIO 5, RST GPIO 22).
   * Status LED pins (Green GPIO 25, Red GPIO 26, Yellow GPIO 27).
   * Piezo Buzzer pin (GPIO 14).
2. **Firmware Architecture (PlatformIO / Arduino):**
   * Non-blocking SPI polling loop (20 Hz).
   * FreeRTOS queue buffering for network dropouts.
   * LittleFS in-memory backup queue.
   * HMAC-SHA256 signature generator matching `app.core.models.events.RFIDRawScanPayload`.
3. **Physical Test & Acceptance Scripts:**
   * Hardware loopback verification over USB serial.
   * Power consumption and brownout protection audit.
