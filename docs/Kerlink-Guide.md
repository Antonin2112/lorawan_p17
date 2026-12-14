# Guide kerlink

# Connecting the Kerlink iFemtoCell to ChirpStack

Short guide to connect the Kerlink Wirnet iFemtoCell gateway to the ChirpStack server (Semtech UDP, port 1700). The server is described in `deployment-debian.md`.

| Item | Content |
| --- | --- |
| Model | Wirnet iFemtoCell, KerOS 3.4.5, `spf` 3.1.0 (Semtech UDP packet forwarder) |
| Gateway ID | `7276FF0039030772` |
| Protocol | Semtech UDP on port 1700. Basics Station is not available on this firmware |
| Configuration used | `/user/spf/etc/global_conf_ttn_eu.json`, section `gateway_conf`: server = IP of the ChirpStack server, ports 1700 / 1700 |
| **Particularity** | `global_conf.json` is recreated at each boot as a link to `global_conf_ttn_eu.json`: edit **this file**, not the EU868 plan file |
| Backup | `global_conf_ttn_eu.json.orig` (original configuration) |
| Logs | No `logread`: check on the server side (`tcpdump`, MQTT) |

> Only the **default** passwords from the Kerlink documentation appear here. The password actually in use is **never written in this repository**.
> 

---

## 1. Find the gateway

From a machine on the same network (the MAC address of the gateway starts with `70:76:ff`, vendor Kerlink):

```bash
nmap -sn <LAN_NETWORK>        # example: 192.168.1.0/24
```

## 2. Connect and check the firmware

```bash
ssh root@<GATEWAY_IP>
opkg list | grep -E "keros|spf"
```

Expected: `keros 3.4.5`, `spf 3.1.0`.

### Default credentials (Kerlink documentation)

| Account | Default password |
| --- | --- |
| `root` | `pdmk-$serialno` (see below) |
| `usbuser` | `USBklkPassword` |
| `admin` | `pwd4admin` |

To prevent web robots from attacking the gateway with standard logins such as `root`/`root`, the default `root` password is built from the **last 6 characters of the serial number**: `pdmk-$serialno`. The serial number is the CPU module S/N for Wirnet iBTS, the EUI for Wirnet iZeptoCell, and the board ID for the other Wirnet gateways (such as the iFemtoCell).

Example from the Kerlink documentation: for the serial number `641ATe0507DD`, the password is `pdmk-0507DD` (case sensitive).

> These defaults are public. Change all three passwords as soon as the gateway is connected (section 7).
> 

## 3. Get the gateway ID

```bash
grep gateway_ID /user/spf/etc/local_conf.json
```

Result: `7276FF0039030772`.

> Use this ID, **not** the EUI derived from the MAC address (`7076fffffe0207d5`): a gateway created with the MAC-based EUI stays *Never seen*.
> 

## 4. Create the gateway in ChirpStack

*Tenant, Gateways, Add gateway*: name `kerlink-ifemtocell-01`, gateway ID `7276ff0039030772`. Until the forwarder reaches the server, it shows *Never seen*.

## 5. Point the forwarder to the server

On the gateway, edit the file the boot script uses (`global_conf.json` is a link to it):

```bash
cd /user/spf/etc
ls -la global_conf.json      # global_conf.json -> global_conf_ttn_eu.json
cp global_conf_ttn_eu.json global_conf_ttn_eu.json.orig        # backup of the original
sed -i 's/"server_address": *"[^"]*"/"server_address": "<SERVER_IP>"/' global_conf_ttn_eu.json
sed -i 's/"serv_port_up": *[0-9]*/"serv_port_up": 1700/' global_conf_ttn_eu.json
sed -i 's/"serv_port_down": *[0-9]*/"serv_port_down": 1700/' global_conf_ttn_eu.json
grep -E "server_address|serv_port" global_conf_ttn_eu.json
reboot
```

Expected after the edit:

```json
"gateway_conf": {
    "server_address": "<SERVER_IP>",
    "serv_port_up": 1700,
    "serv_port_down": 1700,
    "keepalive_interval": 10,
    "stat_interval": 30
}
```

The factory file points to `eu1.cloud.thethings.network` with ports 1700 / 1701. The `.orig` copy keeps this configuration, and a second copy outside the repository is recommended:

```bash
scp root@<GATEWAY_IP>:/user/spf/etc/global_conf_ttn_eu.json.orig .
```

## 6. Verify

| Check | Command or place | Expected |
| --- | --- | --- |
| Link | `ls -la /user/spf/etc/global_conf.json` (after the reboot) | Still a link to `global_conf_ttn_eu.json` |
| ChirpStack | Gateways | **Online**, *Last seen* updated, region `eu868` |
| UDP traffic (on the server) | `sudo tcpdump -ni any udp port 1700` | Packets in both directions between the gateway and the server |
| MQTT (on the server) | `docker compose exec mosquitto mosquitto_sub -t 'eu868/gateway/#' -v` | `state/conn`, `event/stats`, and `event/up` messages |
| Radio | Gateway, *LoRaWAN frames* | Frames of neighbouring devices (metadata only, the content is encrypted), or of our own node |

Resilience: reboot the gateway, then the server. The gateway must come back **Online** by itself each time.

## 7. Troubleshooting and security

| Symptom | Cause | Fix |
| --- | --- | --- |
| *Never seen* | Gateway created with the MAC-based EUI, wrong `server_address`, UDP 1700 blocked | Check the gateway ID (section 3), the file content, and run `tcpdump` on the server |
| No downlink | Port down set to 1701 (the factory value) | `serv_port_down` must be **1700** |
| Edit lost after reboot | `global_conf.json` was edited | Edit `global_conf_ttn_eu.json` |
| *Never seen* after a network change | The IP of the server changed | Repeat the `sed` on `server_address`, then reboot |
| No logs on the gateway | No `logread` on KerOS 3.4.5 | Use `tcpdump` and MQTT on the server |

| Security point | Action |
| --- | --- |
| Default passwords (`root`, `usbuser`, `admin`) | Change them with `passwd <user>` and store them in a password manager. The `root` default can be derived from the hostname, so it must not stay in use |
| UDP forwarder not authenticated | Anyone who can reach port 1700 can inject frames: allow it only from the gateways |
| Future improvement | Upgrade KerOS 3 to 6 and use Basics Station with TLS. There is no downgrade possible from KerOS 6.3 onwards, so it needs the approval of the supervisors |

## 8. Result

| Criterion | Status |
| --- | --- |
| Gateway Online in ChirpStack | Yes |
| Survives a reboot of the gateway | Yes |
| Survives a reboot of the server | Yes |
| Real radio reception | Yes (antenna, concentrator, EU868 plan) |
| Bridge, MQTT, ChirpStack chain | Yes |
