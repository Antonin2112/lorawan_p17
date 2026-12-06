#include <Arduino.h>
#include <RadioLib.h>
#include <U8g2lib.h>
#include "config.h"

#define VEXT_PIN 36   // alimentation de l'écran (LOW = allumé)
#define LED_PIN  35   // LED blanche de la carte

// Écran OLED (I2C logiciel : horloge=18, données=17, reset=21)
U8G2_SSD1306_128X64_NONAME_F_SW_I2C oled(U8G2_R0, /*clock=*/18, /*data=*/17, /*reset=*/21);

uint32_t uplinkCount = 0;
bool ledOn = false;

// Affiche jusqu'à 4 lignes de texte
void oledShow(const char* l1, const char* l2 = "", const char* l3 = "", const char* l4 = "") {
  oled.clearBuffer();
  oled.setFont(u8g2_font_6x12_tf);
  oled.drawStr(0, 12, l1);
  oled.drawStr(0, 28, l2);
  oled.drawStr(0, 44, l3);
  oled.drawStr(0, 60, l4);
  oled.sendBuffer();
}

void setup() {
  Serial.begin(115200);
  delay(2000);

  // LED de la carte
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);

  // Alimenter l'écran (Vext) puis l'initialiser
  pinMode(VEXT_PIN, OUTPUT);
  digitalWrite(VEXT_PIN, LOW);
  delay(100);
  oled.begin();
  oledShow("LoRaWAN OTAA", "Radio init...");

  Serial.println(F("\nSetup ... "));
  Serial.println(F("Initialise the radio"));
  ConfigLoRa_t config;
  config.frequency = 868;
  int state = radio.begin(config);
  if (state != RADIOLIB_ERR_NONE) {
    char b[24]; snprintf(b, sizeof b, "Erreur %d", state);
    oledShow("Radio KO", b);
  }
  debug(state != RADIOLIB_ERR_NONE, F("Initialise radio failed"), state, true);

  state = node.beginOTAA(joinEUI, devEUI, nwkKey, appKey);
  debug(state != RADIOLIB_ERR_NONE, F("Initialise node failed"), state, true);

  Serial.println(F("Join ('login') the LoRaWAN Network"));
  uint8_t attempt = 1;
  oledShow("LoRaWAN OTAA", "Join en cours...", "Essai 1");
  state = node.activateOTAA();
  while (state != RADIOLIB_LORAWAN_NEW_SESSION) {
    debug(true, F("Join failed, retry in 20 s"), state, false);
    char b1[24], b2[24];
    snprintf(b1, sizeof b1, "Join KO (%d)", state);
    snprintf(b2, sizeof b2, "Essai %u", attempt + 1);
    oledShow("LoRaWAN OTAA", b1, b2, "Nouvel essai 20 s");
    delay(20000);
    attempt++;
    state = node.activateOTAA();
  }

  Serial.println(F("Ready!\n"));
  oledShow("LoRaWAN OTAA", "Join OK !", "Pret");
  delay(1500);
}
void loop() {
  Serial.println(F("Sending uplink"));

  // Charge utile : température puce (centièmes de °C), uptime (minutes), état LED
  int16_t  temp   = (int16_t)(temperatureRead() * 100.0f);
  uint16_t uptime = (uint16_t)(millis() / 60000UL);

  uint8_t uplinkPayload[5];
  uplinkPayload[0] = highByte((uint16_t)temp);
  uplinkPayload[1] = lowByte((uint16_t)temp);
  uplinkPayload[2] = highByte(uptime);
  uplinkPayload[3] = lowByte(uptime);
  uplinkPayload[4] = ledOn ? 1 : 0;

  oledShow("LoRaWAN OTAA", "Envoi en cours...");

  // Envoi + réception éventuelle d'un downlink
  uint8_t downBuf[16];
  size_t downLen = sizeof(downBuf);
  int16_t state = node.sendReceive(uplinkPayload, sizeof(uplinkPayload), 1, downBuf, &downLen);
  debug(state < RADIOLIB_ERR_NONE, F("Error in sendReceive"), state, false);
  uplinkCount++;

  if (state > 0 && downLen > 0) {
    Serial.println(F("Received a downlink"));
    ledOn = (downBuf[0] == 1);          // 01 = LED allumée, 00 = éteinte
    digitalWrite(LED_PIN, ledOn ? HIGH : LOW);
  } else {
    Serial.println(F("No downlink received"));
  }

  char l2[24], l3[24];
  snprintf(l2, sizeof l2, "Uplink #%lu", (unsigned long)uplinkCount);
  snprintf(l3, sizeof l3, "T=%.1fC LED=%s", temp / 100.0f, ledOn ? "ON" : "OFF");

  // Compte à rebours jusqu'au prochain envoi
  for (uint32_t s = uplinkIntervalSeconds; s > 0; s--) {
    char l4[24];
    snprintf(l4, sizeof l4, "Suivant dans %lus", (unsigned long)s);
    oledShow(state < 0 ? "Erreur envoi" : "Join OK", l2, l3, l4);
    delay(1000);
  }
}