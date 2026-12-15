#!/usr/bin/env python3
"""Start, provision and run the local P17 ChirpStack lab."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import secrets
from shutil import copyfile
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / ".chirpstack-lab"
ENV_FILE = LAB / ".env"
TOKEN_FILE = LAB / "api-token"
UI = "http://127.0.0.1:8080"
REST = "http://127.0.0.1:8090"
GATEWAY_EUI = "0016c001ff100001"
DEV_EUI = "0200000000000017"
SECRET_NAMES = (
    "POSTGRES_PASSWORD", "API_SECRET", "MQTT_CHIRPSTACK_PASSWORD",
    "MQTT_BRIDGE_PASSWORD", "MQTT_READER_PASSWORD",
)
COMPOSE = [
    "docker", "compose", "--project-name", "p17-chirpstack-lab",
    "--env-file", str(ENV_FILE), "-f", "docker-compose.yml", "-f", "compose.lab.yml",
]


def compose(*args: str, capture: bool = False) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    # Compose gives shell variables priority over the dedicated lab env file.
    for name in SECRET_NAMES:
        env.pop(name, None)
    return subprocess.run(
        [*COMPOSE, *args], cwd=ROOT, env=env, check=True, text=True, capture_output=capture,
    )


def prepare_lab() -> str:
    LAB.mkdir(mode=0o700, exist_ok=True)
    # Keep generated credentials and simulator state out of Git in this checkout.
    ignore_file = LAB / ".gitignore"
    if not ignore_file.exists():
        ignore_file.write_text("*\n", encoding="utf-8")
    if not ENV_FILE.exists():
        with ENV_FILE.open("x", encoding="utf-8") as file:
            file.writelines(f"{name}={secrets.token_hex(24)}\n" for name in SECRET_NAMES)
            file.write(f"LAB_APP_KEY={secrets.token_hex(16)}\n")
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("LAB_APP_KEY="):
            value = line.split("=", 1)[1]
            if re.fullmatch(r"[0-9a-f]{32}", value):
                return value
    raise SystemExit(f"Invalid or missing LAB_APP_KEY in {ENV_FILE}.")


def prepare_mqtt() -> None:
    source = ROOT / "configuration" / "mosquitto" / "config"
    broker = LAB / "mosquitto"
    broker.mkdir(exist_ok=True)
    for name in ("mosquitto.conf", "acl"):
        copyfile(source / name, broker / name)
    if not (broker / "passwd").exists():
        compose(
            "run", "--rm", "--no-deps", "--entrypoint", "sh", "mosquitto", "-ec",
            'cd /mosquitto/config\n'
            'mosquitto_passwd -b -c passwd.new chirpstack "$MQTT_CHIRPSTACK_PASSWORD"\n'
            'mosquitto_passwd -b passwd.new gateway-bridge "$MQTT_BRIDGE_PASSWORD"\n'
            'mosquitto_passwd -b passwd.new reader "$MQTT_READER_PASSWORD"\n'
            'chown mosquitto:mosquitto passwd.new\n'
            'chmod 600 passwd.new\n'
            'mv passwd.new passwd',
        )


def wait_for_http() -> None:
    print("Waiting for ChirpStack and its REST API...", flush=True)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            for url in (UI, REST):
                with urlopen(url, timeout=2):
                    pass
            return
        except OSError:
            time.sleep(2)
    raise SystemExit("ChirpStack did not respond. Run 'python scripts/lab.py logs' for details.")


def tenant_id(token: str) -> str:
    req = Request(f"{REST}/api/tenants?limit=10", headers={"Grpc-Metadata-Authorization": f"Bearer {token}"})
    with urlopen(req, timeout=10) as response:
        tenants = json.load(response).get("result", [])
    for tenant in tenants:
        if tenant["name"] == "ChirpStack":
            return tenant["id"]
    raise SystemExit("The lab expects the default 'ChirpStack' tenant.")


def lab_api_access() -> tuple[str, str]:
    if TOKEN_FILE.exists():
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        try:
            return token, tenant_id(token)
        except HTTPError as error:
            if error.code not in (401, 403):
                raise
    result = compose("exec", "-T", "chirpstack", "chirpstack", "--config", "/etc/chirpstack",
                     "create-api-key", "--name", "local-p17-lab", capture=True)
    match = re.search(r"^token:\s*(\S+)", result.stdout, flags=re.M)
    if not match:
        raise SystemExit("ChirpStack did not return a lab API token.")
    token = match[1]
    TOKEN_FILE.write_text(token + "\n", encoding="utf-8")
    return token, tenant_id(token)


def start() -> None:
    app_key = prepare_lab()
    prepare_mqtt()
    compose("up", "-d", "chirpstack", "chirpstack-rest-api", "chirpstack-gateway-bridge")
    wait_for_http()
    token, tenant = lab_api_access()
    subprocess.run(
        [sys.executable, "scripts/provision.py", "--api", REST, "--tenant-id", tenant,
         "--gateway-eui", GATEWAY_EUI, "--gateway-name", "virtual-gateway", "--dev-eui", DEV_EUI,
         "--no-instructions"],
        cwd=ROOT, env={**os.environ, "CHIRPSTACK_API_KEY": token, "CHIRPSTACK_DEVICE_APP_KEY": app_key},
        check=True,
    )
    print(f"Ready: {UI}\nOpen campus-test / node-01, then run 'python scripts/lab.py simulate'.")


def simulate(interval: int, count: int) -> None:
    if not ENV_FILE.exists():
        raise SystemExit("Start the lab first with 'python scripts/lab.py start'.")
    app_key = prepare_lab()
    subprocess.run(
        [sys.executable, "scripts/virtual_gateway.py", "--server", "127.0.0.1", "--port", "1700",
         "--gateway-eui", GATEWAY_EUI, "--dev-eui", DEV_EUI, "--join-eui", "0000000000000000",
         "--state-file", str(LAB / "gateway-state.json"), "--interval", str(interval), "--count", str(count)],
        cwd=ROOT, env={**os.environ, "APP_KEY": app_key}, check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("start", help="start Docker services and provision the lab")
    simulator = commands.add_parser("simulate", help="send simulated LoRaWAN traffic")
    simulator.add_argument("--interval", type=int, default=20, help="initial interval in seconds")
    simulator.add_argument("--count", type=int, default=0, help="uplinks to send (0 = until stopped)")
    commands.add_parser("stop", help="stop the lab while retaining its data")
    commands.add_parser("logs", help="show recent lab service logs")
    args = parser.parse_args()
    if args.command == "simulate" and (args.interval < 1 or args.count < 0):
        parser.error("--interval must be positive and --count must be non-negative")

    try:
        if args.command == "start":
            start()
        elif args.command == "simulate":
            simulate(args.interval, args.count)
        elif not ENV_FILE.exists():
            raise SystemExit("The lab has not been started on this checkout.")
        elif args.command == "stop":
            compose("stop")
        else:
            compose("logs", "--tail", "100", "chirpstack", "chirpstack-gateway-bridge", "postgres", "mosquitto")
    except FileNotFoundError as error:
        raise SystemExit(f"Required command or file not found: {error.filename}.") from None
    except subprocess.CalledProcessError as error:
        detail = f"\n{error.stderr.strip()}" if error.stderr else ""
        raise SystemExit(f"Lab command failed (exit {error.returncode}).{detail}") from None
    except (URLError, TimeoutError) as error:
        raise SystemExit(f"Could not reach the local ChirpStack REST API: {error}.") from None
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
