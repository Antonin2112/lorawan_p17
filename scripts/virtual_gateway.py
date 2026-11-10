#!/usr/bin/env python3
"""
Simulateur de passerelle LoRaWAN et d'équipement OTAA (Semtech UDP Protocol)
"""

import socket
import struct
import time
import json
import argparse
import random
import sys

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives import cmac
except ImportError:
    print("La bibliothèque 'cryptography' est requise. Installez-la avec : pip install cryptography")
    sys.exit(1)


def aes_128_encrypt(key: bytes, data: bytes) -> bytes:
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    encryptor = cipher.encryptor()
    return encryptor.update(data) + encryptor.finalize()


def aes_cmac(key: bytes, data: bytes) -> bytes:
    c = cmac.CMAC(algorithms.AES(key))
    c.update(data)
    return c.finalize()


def lorawan_encrypt_payload(key: bytes, dev_addr: bytes, fcnt: int, is_downlink: bool, payload: bytes) -> bytes:
    out = bytearray()
    direction = 1 if is_downlink else 0
    num_blocks = (len(payload) + 15) // 16

    for i in range(1, num_blocks + 1):
        ai = struct.pack("<B4sBIIBB", 0x01, b"\x00\x00\x00\x00", direction, int.from_bytes(dev_addr, 'little'), fcnt, 0x00, i)
        si = aes_128_encrypt(key, ai)
        block_len = min(16, len(payload) - (i - 1) * 16)
        for j in range(block_len):
            out.append(payload[(i - 1) * 16 + j] ^ si[j])
    return bytes(out)


def calculate_mic(key: bytes, msg: bytes, dev_addr: bytes, fcnt: int, is_downlink: bool) -> bytes:
    direction = 1 if is_downlink else 0
    b0 = struct.pack("<B4sBIIBB", 0x49, b"\x00\x00\x00\x00", direction, int.from_bytes(dev_addr, 'little'), fcnt, 0x00, len(msg))
    cmac_res = aes_cmac(key, b0 + msg)
    return cmac_res[:4]


class VirtualGatewayNode:
    def __init__(self, server_host, server_port, gw_eui_hex, dev_eui_hex, app_key_hex, join_eui_hex="0000000000000000"):
        self.server_addr = (server_host, server_port)
        self.gw_eui = bytes.fromhex(gw_eui_hex)
        self.dev_eui = bytes.fromhex(dev_eui_hex)
        self.app_key = bytes.fromhex(app_key_hex)
        self.join_eui = bytes.fromhex(join_eui_hex)
        
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(2.0)
        
        self.dev_nonce = random.randint(1, 65535)
        self.fcnt_up = 0
        self.dev_addr = None
        self.nwk_skey = None
        self.app_skey = None
        self.interval = 60

    def send_udp_packet(self, identifier, data=b""):
        token = random.randint(0, 65535)
        header = struct.pack("!BHB", 0x02, token, identifier)
        if identifier in (0x00, 0x02):  # PUSH_DATA, PULL_DATA
            header += self.gw_eui
        packet = header + data
        self.sock.sendto(packet, self.server_addr)
        return token

    def send_gateway_stats(self):
        import time
        stat_data = {
            "stat": {
                "time": time.strftime("%Y-%m-%d %H:%M:%S GMT", time.gmtime()),
                "rxnb": self.fcnt_up,
                "rxok": self.fcnt_up,
                "rxfw": self.fcnt_up,
                "ackr": 100.0,
                "dwnb": 0,
                "txnb": 0
            }
        }
        json_data = json.dumps(stat_data).encode("utf-8")
        self.send_udp_packet(0x00, json_data)

    def send_pull_data(self):
        self.send_udp_packet(0x02)

    def push_lora_frame(self, phy_payload, freq=868.1, sf=7):
        import base64
        rxpk = {
            "rxpk": [{
                "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "tmst": int(time.time() * 1000000) & 0xFFFFFFFF,
                "freq": freq,
                "chan": 0,
                "rfch": 0,
                "stat": 1,
                "modu": "LORA",
                "datr": f"SF{sf}BW125",
                "codr": "4/5",
                "rssi": -45,
                "lsnr": 9.5,
                "size": len(phy_payload),
                "data": base64.b64encode(phy_payload).decode('utf-8')
            }]
        }
        json_data = json.dumps(rxpk).encode('utf-8')
        self.send_udp_packet(0x00, json_data)

    def otaa_join(self):
        print(f"[*] Envoi de la requête Join-Request (DevEUI: {self.dev_eui.hex().upper()})...")
        mhdr = b"\x00"
        payload = mhdr + self.join_eui[::-1] + self.dev_eui[::-1] + struct.pack("<H", self.dev_nonce)
        mic = aes_cmac(self.app_key, payload)[:4]
        phy_payload = payload + mic

        self.push_lora_frame(phy_payload)
        
        start_time = time.time()
        while time.time() - start_time < 10:
            self.send_pull_data()
            try:
                data, _ = self.sock.recvfrom(2048)
                if len(data) > 4 and data[3] == 0x03:  # PULL_RESP
                    import base64
                    payload_json = json.loads(data[4:].decode('utf-8'))
                    if "txpk" in payload_json:
                        raw_rx = base64.b64decode(payload_json["txpk"]["data"])
                        self.parse_join_accept(raw_rx)
                        print("[+] Join-Accept reçu ! Clés NwkSKey et AppSKey dérivées.")
                        return True
            except socket.timeout:
                continue
        print("[-] Échec du Join-Accept. Vérifiez que la passerelle et le DevEUI/AppKey sont configurés dans ChirpStack.")
        return False

    def parse_join_accept(self, raw_data):
        decrypted = aes_128_encrypt(self.app_key, raw_data[1:])
        ja_data = raw_data[:1] + decrypted
        
        join_nonce = ja_data[1:4]
        net_id = ja_data[4:7]
        self.dev_addr = ja_data[7:11]
        
        dev_nonce_bytes = struct.pack("<H", self.dev_nonce)
        
        b_nwk = b"\x01" + join_nonce + net_id + dev_nonce_bytes + b"\x00" * 7
        b_app = b"\x02" + join_nonce + net_id + dev_nonce_bytes + b"\x00" * 7
        
        self.nwk_skey = aes_128_encrypt(self.app_key, b_nwk)
        self.app_skey = aes_128_encrypt(self.app_key, b_app)

    def send_sensor_uplink(self, temp_c=21.5, hum_pct=45.0, bat_v=4.1):
        if not self.dev_addr or not self.app_skey:
            return

        version = 0x01
        temp_raw = int(temp_c * 100)
        hum_raw = int(hum_pct / 0.5) & 0xFF
        bat_raw = int(bat_v * 1000) & 0xFFFF
        
        app_payload = struct.pack(">BhBH", version, temp_raw, hum_raw, bat_raw)
        encrypted_payload = lorawan_encrypt_payload(self.app_skey, self.dev_addr, self.fcnt_up, False, app_payload)

        mhdr = b"\x40"
        fctrl = b"\x80"
        fcnt_bytes = struct.pack("<H", self.fcnt_up)
        fport = b"\x01"
        
        mac_header = mhdr + self.dev_addr + fctrl + fcnt_bytes + fport
        msg_to_sign = mac_header + encrypted_payload
        
        mic = calculate_mic(self.nwk_skey, msg_to_sign, self.dev_addr, self.fcnt_up, False)
        phy_payload = msg_to_sign + mic

        print(f"[*] Uplink #{self.fcnt_up} -> Temp: {temp_c}°C | Hum: {hum_pct}% | Batterie: {bat_v}V")
        self.push_lora_frame(phy_payload)
        self.fcnt_up += 1

    def run(self):
        if not self.otaa_join():
            return
        
        last_pull = 0
        last_uplink = 0

        while True:
            now = time.time()
            if now - last_pull > 10:
                self.send_pull_data()
                self.send_gateway_stats()
                last_pull = now

            if now - last_uplink > self.interval:
                temp = round(21.0 + random.uniform(-0.5, 0.5), 2)
                hum = round(45.0 + random.uniform(-2.0, 2.0), 1)
                bat = round(4.1 - (self.fcnt_up * 0.001), 3)
                self.send_sensor_uplink(temp, hum, bat)
                last_uplink = now

            try:
                data, _ = self.sock.recvfrom(2048)
                if len(data) > 4 and data[3] == 0x03:
                    print("[+] Downlink reçu de ChirpStack !")
            except socket.timeout:
                pass
            time.sleep(0.5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulateur LoRaWAN ChirpStack v4")
    parser.add_argument("--server", default="127.0.0.1", help="Adresse IP du Gateway Bridge")
    parser.add_argument("--port", type=int, default=1700, help="Port UDP (1700)")
    parser.add_argument("--gateway-eui", default="0016c001ff100001", help="Gateway EUI Hex (64 bits)")
    parser.add_argument("--dev-eui", required=True, help="DevEUI Hex (64 bits)")
    parser.add_argument("--app-key", required=True, help="AppKey Hex (128 bits)")
    
    args = parser.parse_args()
    
    node = VirtualGatewayNode(
        args.server, 
        args.port, 
        args.gateway_eui.replace("-", ""), 
        args.dev_eui.replace("-", ""), 
        args.app_key.replace("-", "")
    )
    node.run()