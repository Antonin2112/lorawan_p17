# lorawan_p17: private LoRaWAN network (ChirpStack v4)

Proof of concept of a **private LoRaWAN network** for the ESILV project PI² n°017 (*lorawan.devinci.fr*, Team 1). It runs the open-source ChirpStack v4 on a Raspberry Pi 4 (target: a Debian VM of the school), with a Kerlink Wirnet iFemtoCell gateway and a Heltec WiFi LoRa 32 V3 node.

| Item | Choice |
|---|---|
| Network server | ChirpStack v4 (Docker Compose) |
| Radio band | EU868 |
| Gateway | Kerlink Wirnet iFemtoCell (KerOS 3.4.5), Semtech UDP on port 1700 |
| Node | Heltec WiFi LoRa 32 V3, OTAA, one uplink per minute, downlink LED command |
| Web access | HTTPS through Nginx |
| Messaging | Mosquitto (MQTT) with authentication and ACL |

## Architecture

```
Sensor (radio) ──► Kerlink (UDP 1700)──► Gateway Bridge (MQTT (auth)) ──► Mosquitto (MQTT(auth))
──► ChirpStack ──► applications (PostgreSQL + Redis) ──►Browser ( HTTPS 443) ──► Nginx ──► ChirpStack web interface
```

| Service | Role |
|---|---|
| `nginx` | HTTPS entry point (443), redirects 80; the only service that reaches the web interface |
| `chirpstack` | Network, join and application server, web interface |
| `chirpstack-gateway-bridge` | Gateway UDP packets to MQTT |
| `mosquitto` | MQTT broker (login required, listens on `127.0.0.1` only) |
| `chirpstack-rest-api` | REST API (`127.0.0.1` only) |
| `postgres` | Persistent data: devices, AppKeys, gateways |
| `redis` | Sessions, deduplication, downlink queue |

## Repository layout

| Path | Content |
|---|---|
| `docker-compose.yml` | The seven services |
| `.env.example` | Template of the secrets (copy to `.env`, never commit `.env`) |
| `configuration/` | `chirpstack/`, `chirpstack-gateway-bridge/`, `mosquitto/config/` (config and ACL), `nginx/`, `postgresql/initdb/` |
| `scripts/` | `backup.sh` (daily PostgreSQL dump), `setup-mqtt-auth.sh` (MQTT accounts), `gen-selfsigned-cert.sh` (test certificate), `virtual_gateway.py` (gateway and node simulator) |
| `codecs/` | JavaScript payload decoders for ChirpStack |
| `firmware/heltec-v3-otaa/` | PlatformIO firmware of the Heltec V3 node |
| `docs/` | Guides (see below) |

## Documentation

| Guide | Content |
|---|---|
| [`docs/deployment-debian.md`](docs/deployment-debian.md) | Deploy the stack on a Debian VM: requirements, Docker, secrets, certificate, MQTT, backups, update, validation |
| [`docs/guide-kerlink.md`](docs/guide-kerlink.md) | Connect the Kerlink gateway to the server |
| [`docs/chirpstack-guide.md`](docs/chirpstack-guide.md) | Use ChirpStack: tenants, gateway, device profile, application, device, downlink, decoder, MQTT, roles |
| [`docs/security-hardening.md`](docs/security-hardening.md) | Why and how of HTTPS and MQTT authentication, with the problems met |

## Team

Project 17, Team 1, ESILV: Sai Sumanth Moparthi, Ra'iarii Ollivier, Antonin Ronseray, Thomas Stoltz, Noé Spychala.
