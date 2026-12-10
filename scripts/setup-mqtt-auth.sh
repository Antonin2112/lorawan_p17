#!/usr/bin/env bash
# Creates the Mosquitto password file from the passwords stored in .env
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a

DIR="$PWD/configuration/mosquitto/config"
rm -f "$DIR/passwd"

add_user() {  # $1 = user, $2 = password, $3 = -c for the first user
  docker run --rm -v "$DIR:/work" eclipse-mosquitto:2 \
    mosquitto_passwd -b ${3:-} /work/passwd "$1" "$2"
}

add_user chirpstack     "$MQTT_CHIRPSTACK_PASSWORD" -c
add_user gateway-bridge "$MQTT_BRIDGE_PASSWORD"
add_user reader         "$MQTT_READER_PASSWORD"
echo "passwd file created."
