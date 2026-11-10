// Codec ChirpStack v4 - Format devinci-node v1

/**
 * Decode uplink function
 * @param {object} input
 * @param {number[]} input.bytes Byte array containing the uplink payload
 * @param {number} input.fPort Uplink fPort
 * @param {Record<string, string>} input.variables Device variables
 * 
 * @returns {{data: object, errors?: string[], warnings?: string[]}}
 */
function decodeUplink(input) {
  var bytes = input.bytes;
  var fPort = input.fPort;

  // 1. ERREURS BLOQUANTES (Trame invalide ou corrompue)
  if (fPort !== 1) {
    return { errors: ["Port non supporté (fPort 1 attendu)"] };
  }

  if (bytes.length < 6) {
    return { errors: ["Taille de trame invalide (6 octets attendus)"] };
  }

  var version = bytes[0];
  if (version !== 0x01) {
    return { errors: ["Version de format de trame inconnue"] };
  }

  // 2. DÉCODAGE DES DONNÉES
  // Octets 1-2 : Température en int16 Big-Endian (résolution 0.01 °C)
  var rawTemp = (bytes[1] << 8) | bytes[2];
  if (rawTemp & 0x8000) rawTemp -= 0x10000; // Signe négatif
  var temp = rawTemp === 0x7FFF ? null : rawTemp / 100.0;

  // Octet 3 : Humidité relative en uint8 (pas de 0.5 %)
  var rawHum = bytes[3];
  var hum = rawHum === 0xFF ? null : rawHum * 0.5;

  // Octets 4-5 : Tension batterie en uint16 Big-Endian (mV -> V)
  var rawBat = (bytes[4] << 8) | bytes[5];
  var bat = rawBat === 0x0000 ? null : rawBat / 1000.0;

  // 3. AVERTISSEMENTS NON BLOQUANTS
  var warnings = [];
  if (bat !== null && bat < 3.3) {
    warnings.push("Batterie faible (< 3.3V)");
  }

  return {
    data: {
      format_version: version,
      temperature_c: temp,
      humidity_pct: hum,
      battery_v: bat
    },
    warnings: warnings
  };
}

/**
 * Encode downlink function
 * @param {object} input
 * @param {object} input.data Object representing the payload to encode
 * @param {Record<string, string>} input.variables Device variables
 * 
 * @returns {{bytes: number[], fPort?: number, errors?: string[], warnings?: string[]}}
 */
function encodeDownlink(input) {
  // fPort 2 : Modification de l'intervalle d'émission (uint16 en secondes, min 60s)
  var interval = input.data.interval_s || 60;
  if (interval < 60) interval = 60;

  return {
    fPort: 2,
    bytes: [(interval >> 8) & 0xFF, interval & 0xFF]
  };
}