#include <Arduino.h>
#include <RadioLib.h>

// Heltec WiFi LoRa 32 V3 : SX1262 (NSS, DIO1, RST, BUSY)
SX1262 radio = new Module(8, 14, 12, 13);

void setup() {
  Serial.begin(115200);
  delay(3000);
  Serial.print("SX1262 init ... ");
  int state = radio.begin(868.1);
  if (state == RADIOLIB_ERR_NONE) {
    Serial.println("OK");
  } else {
    Serial.print("ERREUR ");
    Serial.println(state);
  }
}

void loop() {}