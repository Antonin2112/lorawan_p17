# Chirpstack-guide

# ChirpStack guide: from a fresh install to the first uplink

Short step-by-step guide to use the ChirpStack v4 web interface of project 17 (tested on v4.20). The local lab below starts its own stack. For the physical proof of concept in sections 1–11, start from the running stack described in [the Debian deployment guide](deployment-debian.md).

| Object | Example name |
| --- | --- |
| Gateway | `kerlink-ifemtocell-01` |
| Device profile | `Devinci-Test` |
| Application | `Home-test` |
| Device | `heltec-01` |

---

## Local lab without radio hardware

The Python simulator acts as a device and a gateway. It sends LoRaWAN frames to the Gateway Bridge over Semtech UDP. The bridge forwards them through Mosquitto (the MQTT broker) to ChirpStack, which authenticates the device, decodes its sensor payload and schedules commands.

### Start and provision the lab

From the repository root, with Python 3.10+ and Docker Compose v2.24.4+ running:

```bash
python -m pip install "cryptography>=41"
python scripts/lab.py start
```

The launcher creates an isolated Compose project named `p17-chirpstack-lab`. It generates its database password, API secret, MQTT credentials and device AppKey in the Git-ignored `.chirpstack-lab/` directory. It creates a separate Mosquitto password file and reuses the repository's broker configuration and access rules. The web interface, REST API, MQTT and Semtech UDP are exposed on loopback. Keep `.chirpstack-lab/` between runs so it stays in sync with the Docker volumes. Use `python3` if that is the Python command on your machine.

Once the network server and REST API respond, `scripts/provision.py` registers these resources in the **ChirpStack** tenant. Restarting the lab reuses them.

| Resource | Value |
| --- | --- |
| Gateway | `virtual-gateway`, Gateway ID `0016c001ff100001` |
| Device profile | `devinci-node v1 (EU868, 1.0.4, OTAA)`, regional revision `RP002-1.0.3` |
| Application | `campus-test` |
| Device | `node-01`, DevEUI `0200000000000017`, Class A with OTAA |
| Codec | [`codecs/devinci-node-v1.js`](../codecs/devinci-node-v1.js) |

### Check the join and the uplink

1. When the launcher prints `Ready`, open [the local ChirpStack UI](http://127.0.0.1:8080). Sign in with `admin` / `admin` on a fresh lab, or use your current lab password.
2. Select **ChirpStack → Applications → campus-test → node-01**. Open the **Events** and **LoRaWAN frames** tabs before starting the simulator.
3. In a separate terminal at the repository root, run `python scripts/lab.py simulate`. The simulator sends an uplink every 20 seconds initially. Add `--count 1` for a single uplink.

The terminal shows `connected`, `join-request`, `joined` and `uplink`. **LoRaWAN frames** shows `JoinRequest`, `JoinAccept`, then `UnconfirmedDataUp`. OTAA is the activation exchange that establishes a session using the device's AppKey. Open an `up` event to read the decoded measurements under `object`. For example, `01083f581004` on FPort `1` decodes to:

```json
{
  "format_version": 1,
  "temperature_c": 21.11,
  "humidity_pct": 44,
  "battery_v": 4.1
}
```

### Send a command and verify the new interval

1. Keep the simulator running. After it joins, open the device's **Queue**, set **FPort** to `2`, leave **Confirmed** and **Is encrypted** off, and select **JSON**.
2. Enter `{"interval_s": 120}` and select **Enqueue**. The codec encodes 120 seconds as `0078`. Use whole seconds between 60 and 65,535 for this lab command.
3. Wait for the next uplink. A Class A device listens for commands in the receive windows after it sends an uplink. Look for `UnconfirmedDataDown` in **LoRaWAN frames**, then check the simulator terminal:

   ```text
   [dev] downlink FCnt=0 port=2 payload=0078
   [dev] uplink interval set to 120s by downlink
   ```

If the simulator rejoins, enqueue the command after the join because this profile clears the device queue on activation. Section 8 covers the physical Heltec LED command and uses FPort `1`.

### Stop or troubleshoot the lab

| Symptom | Check |
| --- | --- |
| Docker reports a port conflict | The lab uses TCP `8080`, `8090`, `1883` and UDP `1700`. Stop the local stack that owns the port before retrying |
| The launcher never prints `Ready` | Run `python scripts/lab.py logs` to check ChirpStack, Gateway Bridge, PostgreSQL and Mosquitto |
| No `JoinAccept` | Check the bridge and server logs. Keep `.chirpstack-lab/gateway-state.json` so the simulator remembers its last DevNonce, the counter used during activation |
| Uplink arrives with no `object` | Check FPort `1` and the profile's `devinci-node-v1.js` codec |
| The downlink stays queued | Wait for the next uplink and check that the simulator is running. Enqueue again after a new join |

Stop the simulator with `Ctrl+C`, then run `python scripts/lab.py stop`. This stops the lab containers and retains their volumes and `.chirpstack-lab/` state.

---

## 1. Network Server and tenants

The interface has two levels. The **Network Server** level is the whole ChirpStack installation, seen by the global administrators. A **tenant** is an isolated space inside it: a team, a school, a campus. Each tenant has its own users, gateways, device profiles and applications, and cannot see those of the others.

### 1.1 What is in the Network Server block

| Entry | What it shows | Used for |
| --- | --- | --- |
| **Dashboard** | Overview of the whole installation (active devices and gateways) | Quick health check |
| **Tenants** | List of the tenants and their limits | Create, edit or delete a tenant |
| **Users** | All the user accounts of the installation | Create accounts, make a user global administrator, attach a user to a tenant |
| **API Keys** | Keys not linked to a tenant | Programs that must manage the whole installation |
| **Device Profiles** | Device profiles available at global level | Shared models. The profiles used by our devices are created inside the tenant (section 5) |
| **Regions** | The radio regions enabled in the server configuration | Check that `eu868` is active (read only: it comes from `region_eu868.toml`) |

---

## 2. How ChirpStack is organised

![image.png](image.png)

```
Tenant ─┬─ Gateways
        ├─ Device profiles   (technical settings shared by many devices)
        └─ Applications ──── Devices   (one device = one DevEUI + one AppKey)
```

| Concept | Meaning |
| --- | --- |
| Tenant | An isolated space (a team, a campus) with its own users, gateways and applications |
| Gateway | The radio relay (Kerlink), identified by its gateway ID |
| Device profile | Region, LoRaWAN version, activation mode, class, payload decoder |
| Application | A group of devices that share the same use (for example one experiment) |
| Device | A sensor, identified by its DevEUI, which holds its keys |

---

## 3. Log in and secure the account

| Step | Action |
| --- | --- |
| 1 | Open `https://<server-ip>` and log in with `admin` / `admin` (first start only) |
| 2 | **Change the password** from the user menu (top right) |

---

## 4. Add the gateway

*Tenant, Gateways, Add gateway*

| Field | Value |
| --- | --- |
| Name | `kerlink-ifemtocell-01` |
| Gateway ID | The EUI64 of the gateway (`local_conf.json` on the Kerlink, see `guide-kerlink.md`) |

The gateway turns **Online** in the list when it sends its first statistics (about a minute after the packet forwarder points to the server). Until then it shows *Never seen*.

---

## 5. Create a device profile

*Tenant, Device profiles, Add device profile*

| Tab | Setting |
| --- | --- |
| General | Region `EU868`, MAC version LoRaWAN 1.0.4, ADR algorithm default |
| Join (OTAA/ABP) | Tick **Device supports OTAA** |
| Class-B / Class-C | Leave disabled (class A) |
| Codec | Payload codec **JavaScript functions** (see section 9) |
| Measurements | Automatic detection of the measurement keys, to get graphs on the device dashboard |

One profile can be shared by all devices of the same type.

---

## 6. Create an application and add a device

### 5.1 Application

*Tenant, Applications, Add application*: only a name is needed.

### 5.2 Device

*Application, Add device*

| Field | Value |
| --- | --- |
| Name | `heltec-01` |
| Device EUI | 16 hexadecimal characters, unique (generate or use the one printed on the device) |
| Join EUI | `0000000000000000` |
| Device profile | `Devinci-Test` |

Then open the **OTAA keys** tab and set the **Application key** (the *Generate random* button creates a 128-bit key). One unique AppKey per device.

---

## 7. Watch the first join

Power the device within range of the gateway, then open the device pages:

| Page | What to look for |
| --- | --- |
| **LoRaWAN frames** | `JoinRequest`, `JoinAccept`, then `UnconfirmedDataUp` |
| **Events** | An event `join`, then one `up` per message; click the magnifier for the JSON details |
| **Dashboard** | Link metrics (RSSI, SNR, data rate) and the decoded measurements |

An uplink JSON contains `devAddr`, `fCnt`, `data` (base64), `object` (decoded data), and in `rxInfo` the `rssi` and `snr` seen by the gateway.

---

## 8. Send a downlink (device command)

*Device, Queue*

| Field | Value |
| --- | --- |
| FPort | `1` |
| Format | HEX tab, for example `01` |
| Confirmed | Off |

Click **Enqueue**. In class A, the message is sent right after the **next uplink** of the device (a few seconds to one interval later); then the entry leaves the queue. In our example, `01` switches the LED of the node on and `00` switches it off.

---

## 9. Decode the payload

*Device profile, Codec, JavaScript functions.* Example for our 5-byte payload (temperature in hundredths of °C, uptime in minutes, LED state):

```jsx
function decodeUplink(input) {
  var b = input.bytes;
  var t = (b[0] << 8) | b[1];
  if (t & 0x8000) t -= 0x10000;
  return { data: { chip_temp_c: t / 100, uptime_min: (b[2] << 8) | b[3], led: b[4] } };
}
```

Save with **Submit**. The next uplinks show the readable values in `object`, and the measurements appear on the device dashboard (only for the uplinks received after the change).

---

## 10. Export the data over MQTT

ChirpStack publishes every event on the MQTT broker. The broker requires a username and password. The `reader` account can only read `application/#`; its password is in the `.env` file of the server (never in a document). From the server:

```bash
docker compose exec mosquitto mosquitto_sub -h localhost \
  -u reader -P "$(grep ^MQTT_READER_PASSWORD .env | cut -d= -f2)" -t 'application/#' -v
```

| Topic | Content |
| --- | --- |
| `application/<app-id>/device/<DevEUI>/event/up` | Uplink with the decoded `object` |
| `application/<app-id>/device/<DevEUI>/event/join` | Join events |
| `application/<app-id>/device/<DevEUI>/command/down` | Publish here to enqueue a downlink (needs an account with write rights) |

If nothing arrives, check the Mosquitto logs (`not authorised` means wrong credentials) and that `mqtt` is listed in the `[integration]` section of `chirpstack.toml`.

Other ways to get the data out: the REST API (port 8090 on the server itself, with an API key created in *Tenant, API Keys*) and the integrations of an application (*Application, Integrations*: HTTP, InfluxDB, etc.)

---

## 11. Users and roles

### 11.1 Two levels of rights

| Level | Where it is set | Meaning |
| --- | --- | --- |
| **Global** | *Network Server, Users* | A user is either a **global administrator** (can do anything, in every tenant) or a regular user (no right by default) |
| **Tenant** | *Tenant, Users* | A regular user is **assigned to one or several tenants**, and the rights are given **per tenant** |

A user can also be **disabled** (the *Is active* option) without being deleted.

Network Server, Add user form

### 11.2 The roles

| Role | How to give it | What the user can do |
| --- | --- | --- |
| **Global administrator** | *Network Server, Users*, option *Is admin* | Everything: tenants, users, regions, all gateways, applications and devices of all tenants |
| **Tenant administrator** | *Tenant, Users*, option *Is tenant admin* | Manage the users of the tenant, its gateways, device profiles, applications and devices. Implies the two rights below |
| **Gateway administrator** | *Tenant, Users*, option *Is gateway admin* | Create, edit and delete the gateways of the tenant |
| **Device administrator** | *Tenant, Users*, option *Is device admin* | Manage the applications, device profiles, devices and multicast groups of the tenant |
| **Regular user** (no option ticked) | *Tenant, Users* | Read access to the tenant, no modification |

Tenant, Users, Add user with the role options

Notes:

- The options of a tenant user can be combined (for example gateway admin and device admin).
- A user without rights still sees buttons such as *Add gateway* or *Delete device*, but the server refuses the action.

### 11.3 API keys

| Key | Created in | Scope |
| --- | --- | --- |
| Global key | *Network Server, API Keys* | All tenants, gateways and devices |
| Tenant key | *Tenant, API Keys* | Only the resources of that tenant |

Use a tenant key for a program (a dashboard, a script) and never a global one. The key is displayed **once**, at creation: store it in a password manager, not in the repository.

### 11.4 Use in the school

| Person | Account |
| --- | --- |
| Project administrators (few, one personal account each) | Global administrator |
| Teacher or supervisor | Administrator of the tenant of the class |
| Student working on a node | Device administrator of the tenant |
| Student who only observes | Regular user |
| Program or dashboard | Tenant API key |
- **One tenant per class or team**: users, applications and devices are isolated, and the tenant quotas limit what a group can create.
- **The gateway is shared**: unless a tenant is marked *Private gateways*, its devices can use any gateway, so the Kerlink is declared once and students cannot see or change it.
- **A DevEUI is unique** on the server: each node needs its own DevEUI and AppKey.
- Create the account in *Network Server, Users* (**Is active** on, **Is admin** off), then add it to the tenant in *Tenant, Users* with its role.

References: [https://www.chirpstack.io/docs/chirpstack/use/users.html](https://www.chirpstack.io/docs/chirpstack/use/users.html) and [https://www.chirpstack.io/docs/chirpstack/use/tenants.html](https://www.chirpstack.io/docs/chirpstack/use/tenants.html).
