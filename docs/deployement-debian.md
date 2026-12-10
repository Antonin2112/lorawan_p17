# deployement-debian

# Deploying the LoRaWAN stack on a Debian VM

Step-by-step tutorial to deploy the private LoRaWAN network server (ChirpStack v4) 

- **Repository:** [https://github.com/Antonin2112/lorawan_p17](https://github.com/Antonin2112/lorawan_p17)

---

## 1. Architecture and requirements

| Service | Role |
| --- | --- |
| `chirpstack` | Network server, join server and application server (web interface, port 8080) |
| `chirpstack-gateway-bridge` | Translates the gateway's Semtech UDP packets (port 1700) to MQTT |
| `chirpstack-gateway-bridge-basicstation` | Same role for Basics Station (TCP 3001), prepared but not used |
| `mosquitto` | MQTT broker between the bridge and ChirpStack |
| `postgres` | Persistent data: devices, AppKeys, gateways |
| `redis` | Sessions, deduplication, downlink queue, cache |
| `chirpstack-rest-api` | REST API (port 8090) |

### Sizing

| Resource | Measured on the Raspberry Pi 4 | Recommended for a VM |
| --- | --- | --- |
| RAM | 384 MiB used (OS + 7 containers) | 2 GiB |
| CPU | about 2 % | 1 to 2 vCPU |
| Disk | 2.5 to 3.5 GB (OS, images, volumes) | 30 GB |
| Backups | about 6 KiB per daily dump | 1 GB |

### Network ports

| Port | Protocol | Usage | Exposure |
| --- | --- | --- | --- |
| 22 | TCP | SSH administration | Trusted network only |
| 8080 | TCP | ChirpStack web interface | Local network |
| 1700 | UDP | Semtech packet forwarder (gateway to server) | Gateway only |
| 3001 | TCP | Basics Station | Not used yet |
| 1883 | TCP | Mosquitto MQTT | Loopback (127.0.0.1) only |
| 8090 | TCP | REST API | Loopback (127.0.0.1) only |

The school IT department filters these ports: it only has to allow TCP 8080 for the users, UDP 1700 from the gateways and TCP 22 for the administrators, with nothing else inbound.

---

## 2. Prepare the Debian machine

### 2.1 Prerequisites

- a fixed IP address, reachable by the gateway,
- SSH access with a user that has `sudo`,
- the ports of section 1 opened as described above.

Install the basic tools:

```bash
sudo apt update
sudo apt install -y git curl ca-certificates gnupg
```

### 2.2 Install Docker Engine and Compose

Official method (Docker apt repository), see also [https://docs.docker.com/engine/install/debian/](https://docs.docker.com/engine/install/debian/):

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
| sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Allow your user to run Docker, then log out and back in:

```bash
sudo usermod -aG docker $USER
```

> Members of the `docker` group have root-equivalent rights on the machine. Add only administrators.
> 

Check:

```bash
docker --version
docker compose version
docker run --rm hello-world
```

---

## 3. Deploy the project

### 3.1 Get the code

```bash
cd ~
git clone https://github.com/Antonin2112/lorawan_p17.git
cd lorawan_p17
```

### 3.2 Generate the secrets (`.env`)

The `.env` file holds the database password and the API secret. It is **never committed** (it is listed in `.gitignore`).

```bash
cp .env.example .env
sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 16)/" .env
sed -i "s/^API_SECRET=.*/API_SECRET=$(openssl rand -hex 32)/" .env
chmod 600 .env
```

Check the result without displaying the values on a shared screen: both lines must be filled.

```bash
grep -c "=" .env
```

### 3.3 What is configured

| File | Content |
| --- | --- |
| `docker-compose.yml` | The seven services; ports 1883 and 8090 are bound to `127.0.0.1` |
| `configuration/chirpstack/chirpstack.toml` | Database access (`$POSTGRES_PASSWORD`), enabled region `eu868`, API secret (`$API_SECRET`) |
| `configuration/chirpstack/region_eu868.toml` | EU868 channels, MQTT topic prefix `eu868` |
| `configuration/chirpstack-gateway-bridge/*.toml` | Gateway Bridge configuration (the topic prefix `eu868` must match the region file) |

Only the **EU868** region is enabled. The secrets are written between quotes in the TOML files (`secret="$API_SECRET"`): without quotes the file does not parse.

### 3.4 Start

```bash
docker compose up -d
docker compose ps
```

All services must be `running` (the first start downloads the images and can take a few minutes). To follow the logs:

```bash
docker compose logs -f chirpstack
```

The services use the restart policy `unless-stopped`: the stack restarts by itself after a power cut or a reboot of the machine.

### 3.5 First login

Open `http://<VM_IP>:8080` in a browser.

| Step | Action |
| --- | --- |
| 1 | Log in with the default account `admin` / `admin` |
| 2 | **Change the password immediately** (user menu, top right) |
| 3 | Create the first objects: device profile, application, gateway, device (see `chirpstack-guide.md`) |

---

## 4. Backups and restoration

The PostgreSQL database contains the AppKeys of all devices: it is the only data worth saving (Redis is not backed up: after a loss, OTAA devices simply join again).

### 4.1 Daily backup

`scripts/backup.sh` runs `pg_dump` inside the `postgres` container, compresses the dump and keeps a rolling archive of 7 days.

```bash
chmod +x scripts/backup.sh
./scripts/backup.sh            # manual test
ls -lh ~/backups
crontab -e                     # then add the following line
```

```
0 3 * * * /home/<user>/lorawan_p17/scripts/backup.sh
```

The dumps contain the AppKeys **in clear**: keep them with restricted permissions (`umask 077` in the script) and copy them off the machine to a protected location.

### 4.2 Restoration

```bash
docker compose stop chirpstack
docker compose exec -T postgres psql -U chirpstack -d postgres -c "DROP DATABASE chirpstack;"
docker compose exec -T postgres psql -U chirpstack -d postgres -c "CREATE DATABASE chirpstack;"
gunzip -c ~/backups/<backup_file>.sql.gz | docker compose exec -T postgres psql -U chirpstack -d chirpstack
docker compose start chirpstack
```

Test the restoration once (delete a device, restore, check that it is back) before relying on it.

### 4.3 Two risks to remember

| Risk | Consequence |
| --- | --- |
| `docker compose down -v` | **Deletes the volumes**: all data is lost. Use `docker compose down` without `-v` |
| Disk or SD card corruption after a power cut | Loss of the database: keep off-machine backups |

---

## 5. Update and maintenance

```bash
cd ~/lorawan_p17
./scripts/backup.sh              # always back up first
git pull
docker compose pull
docker compose up -d
docker compose ps
```

Shut down properly before powering off a physical machine: `sudo shutdown now`.

---

## 6. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `chirpstack` container restarts, "TOML parse error" in the logs | Secret not quoted or misspelled in `chirpstack.toml` | Write `secret="$API_SECRET"` and check the variable name |
| Web interface does not load | Container not running, or port 8080 filtered | `docker compose ps`, `docker compose logs chirpstack`, check with the IT department that the port is open |
| Device sends but nothing appears | Wrong DevEUI or AppKey, device not in the application | Compare with the *OTAA keys* tab, read the device *Events* and gateway *LoRaWAN frames* |
| Join refused after the device rebooted | `DevNonce` already used (device does not store its nonces) | Flush the OTAA nonces of the device in ChirpStack, or store the nonces in the firmware |
| Payload not decoded | Codec missing or not saved in the device profile | Device profile, Codec, JavaScript functions, Submit |

---

## 8. Final validation

| Step | Expected |
| --- | --- |
| `docker compose ps` | All services running |
| Web interface | Reachable, new password in place |
| Gateway | Online (see the gateway guide) |
| A device created with its keys (see `chirpstack-guide.md`) | `JoinRequest`, `JoinAccept`, then uplinks visible and decoded |
| Reboot of the machine | The stack and the gateway come back without intervention |