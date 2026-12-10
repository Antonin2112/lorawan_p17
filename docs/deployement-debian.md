# Deploying the LoRaWAN stack on a Debian VM

Step-by-step tutorial to deploy the private LoRaWAN network server (ChirpStack v4).

- **Repository:** [https://github.com/Antonin2112/lorawan_p17](https://github.com/Antonin2112/lorawan_p17)

---

## 1. Architecture and requirements

| Service | Role |
| --- | --- |
| `nginx` | HTTPS reverse proxy: the only entry point to the web interface (ports 80 and 443) |
| `chirpstack` | Network server, join server and application server (web interface, port 8080, internal to Docker) |
| `chirpstack-gateway-bridge` | Translates the gateway's Semtech UDP packets (port 1700) to MQTT |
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
| 443 | TCP | Web interface (HTTPS, through Nginx) | Local network |
| 80 | TCP | Redirects to HTTPS | Local network |
| 1700 | UDP | Semtech packet forwarder (gateway to server) | Gateway only |
| 1883 | TCP | Mosquitto MQTT | Loopback (127.0.0.1) only |
| 8090 | TCP | REST API | Loopback (127.0.0.1) only |

ChirpStack itself (port 8080) is **not published**: only Nginx can reach it, through the Docker network.

The school IT department filters these ports: it only has to allow TCP 443 and 80 for the users, UDP 1700 from the gateways and TCP 22 for the administrators, with nothing else inbound.

---

## 2. Prepare the Debian machine

### 2.1 Prerequisites

- a fixed IP address, reachable by the gateway,
- SSH access with a user that has `sudo`,
- the ports of section 1 opened as described above.

Install the basic tools:

```bash
sudo apt update
sudo apt install -y git curl openssl ca-certificates gnupg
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
| `docker-compose.yml` | The seven services; ports 1883 and 8090 are bound to `127.0.0.1`, ChirpStack's port 8080 is not published |
| `configuration/nginx/default.conf` | HTTPS on 443, redirection from 80, proxy to `chirpstack:8080` |
| `certs/` | TLS certificate and key read by Nginx (`server.crt`, `server.key`). **Never committed** |
| `configuration/chirpstack/chirpstack.toml` | Database access (`$POSTGRES_PASSWORD`), enabled region `eu868`, API secret (`$API_SECRET`) |
| `configuration/chirpstack/region_eu868.toml` | EU868 channels, MQTT topic prefix `eu868` |
| `configuration/chirpstack-gateway-bridge/*.toml` | Gateway Bridge configuration (the topic prefix `eu868` must match the region file) |

Only the **EU868** region is enabled. The secrets are written between quotes in the TOML files (`secret="$API_SECRET"`): without quotes the file does not parse.

### 3.4 TLS certificate

Nginx does not start without `certs/server.crt` and `certs/server.key`, so create them **before** the first start.

| Case | Action |
| --- | --- |
| Test (Raspberry Pi, no DNS name) | Self-signed: `./scripts/gen-selfsigned-cert.sh <VM_IP>`. The browser shows a warning (see section 6) |
| Production | Ask the IT department for a certificate for a DNS name (for example `lorawan.devinci.fr`) and copy it as `certs/server.crt` and `certs/server.key` |

```bash
chmod +x scripts/gen-selfsigned-cert.sh
./scripts/gen-selfsigned-cert.sh <VM_IP>
ls -l certs/
```

The private key must stay readable by its owner only (`chmod 600 certs/server.key`). It is never committed.

### 3.5 Start

```bash
docker compose up -d
docker compose ps
```

All services must be `running` (the first start downloads the images and can take a few minutes). To follow the logs:

```bash
docker compose logs -f chirpstack
```

The services use the restart policy `unless-stopped`: the stack restarts by itself after a power cut or a reboot of the machine.

### 3.6 First login

Open `https://<VM_IP>` in a browser (a self-signed certificate shows a warning, see section 6).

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

The self-signed certificate is valid 365 days: generate a new one before it expires (the script overwrites `certs/`, then `docker compose restart nginx`).

---

## 6. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Browser shows "Not secure" and a crossed-out `https` | Self-signed certificate: the traffic is encrypted but the server identity is not verified by a trusted authority | Normal for tests. In production use the certificate from the IT department |
| `nginx` container restarts, "cannot load certificate" in the logs | `certs/server.crt` or `server.key` missing | Run the script of section 3.4, then `docker compose up -d` |
| `502 Bad Gateway` | `chirpstack` is not running or still starting | `docker compose ps`, `docker compose logs chirpstack`, wait a few seconds |
| `chirpstack` container restarts, "TOML parse error" in the logs | Secret not quoted or misspelled in `chirpstack.toml` | Write `secret="$API_SECRET"` and check the variable name |
| Web interface does not load | Nginx not running, or ports 443/80 filtered | `docker compose ps`, `docker compose logs nginx`, check with the IT department that the ports are open |
| Device sends but nothing appears | Wrong DevEUI or AppKey, device not in the application | Compare with the *OTAA keys* tab, read the device *Events* and gateway *LoRaWAN frames* |
| Join refused after the device rebooted | `DevNonce` already used (device does not store its nonces) | Flush the OTAA nonces of the device in ChirpStack, or store the nonces in the firmware |
| Payload not decoded | Codec missing or not saved in the device profile | Device profile, Codec, JavaScript functions, Submit |

---

## 7. Security checklist

| Point | Status |
| --- | --- |
| Web interface only through HTTPS (Nginx), port 8080 not published | Done |
| `admin` password changed | To do at first login |
| `.env`, `certs/` and the backups never committed | Check `.gitignore` |
| MQTT and REST API on `127.0.0.1` | Done |
| MQTT authentication (and TLS if the broker is exposed) | Next step |
| UDP 1700 not authenticated | Allow it only from the gateways at the firewall |
| Docker bypasses `ufw` for published ports | Publish only what is needed, filter at the network level |

---

## 8. Final validation

| Step | Expected |
| --- | --- |
| `docker compose ps` | All services running |
| `https://<VM_IP>` | Login page, `http://` redirects to `https://` |
| `http://<VM_IP>:8080` from another machine | Connection refused |
| Web interface | New password in place |
| Gateway | Online (see `guide-kerlink.md`) |
| A device created with its keys (see `chirpstack-guide.md`) | `JoinRequest`, `JoinAccept`, then uplinks visible and decoded |
| Reboot of the machine | The stack and the gateway come back without intervention |
