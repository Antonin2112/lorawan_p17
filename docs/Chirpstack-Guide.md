# Chirpstack-guide

# ChirpStack guide: from a fresh install to the first uplink

Short step-by-step guide to use the ChirpStack v4 web interface of project 17 (tested on v4.20). It assumes the stack is running (see `deployment-debian.md`). The examples use the objects of our proof of concept.

| Object | Example name |
| --- | --- |
| Gateway | `kerlink-ifemtocell-01` |
| Device profile | `Devinci-Test` |
| Application | `Home-test` |
| Device | `heltec-01` |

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