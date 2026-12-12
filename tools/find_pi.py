#!/usr/bin/env python3
"""Find Raspberry Pis on your local network.

Works on Windows, macOS and Linux with plain Python 3 (no extra packages).

How it works:
  1. Tries the hostname first (e.g. splitflap.local) in case mDNS just works.
  2. Pings every address on your subnet so devices appear in the ARP table.
  3. Reads the ARP table and picks out Raspberry Pi MAC address prefixes.
  4. Checks SSH (22) and piz-marquee (8080) on each Pi it finds.

Usage:
  python find_pi.py                      # scan your own /24 subnet
  python find_pi.py --subnet 192.168.1.0/24 # scan a specific subnet
  python find_pi.py --host splitflap     # also try this hostname
"""
import argparse
import ipaddress
import platform
import re
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor

# MAC prefixes (OUIs) registered to Raspberry Pi
PI_OUIS = {
    "b8:27:eb",  # Pi 1/2/3 and Zero (Raspberry Pi Foundation)
    "dc:a6:32",  # Pi 4 / 400 (Raspberry Pi Trading)
    "e4:5f:01",  # Pi 4 / 400 / CM4
    "28:cd:c1",  # Pi 4 / Pico W
    "d8:3a:dd",  # Pi 5 / CM5
    "2c:cf:67",  # Pi 5
    "88:a2:9e",  # newer Raspberry Pi devices
}

IS_WINDOWS = platform.system() == "Windows"


def own_ip():
    """IP of the interface used for the LAN (no packets are actually sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def ping(ip):
    if IS_WINDOWS:
        cmd = ["ping", "-n", "1", "-w", "500", str(ip)]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", str(ip)]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def arp_table():
    """Return {ip: mac} from the system ARP table, MACs as aa:bb:cc:dd:ee:ff."""
    out = subprocess.run(["arp", "-a"], capture_output=True, text=True).stdout
    table = {}
    for line in out.splitlines():
        ip = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line)
        mac = re.search(r"([0-9a-fA-F]{1,2}[:-]){5}[0-9a-fA-F]{1,2}", line)
        if ip and mac:
            # normalise: Windows uses dashes, macOS drops leading zeros
            parts = re.split(r"[:-]", mac.group(0).lower())
            table[ip.group(1)] = ":".join(p.zfill(2) for p in parts)
    return table


def port_open(ip, port, timeout=0.5):
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def hostname_of(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except OSError:
        return ""


def main():
    ap = argparse.ArgumentParser(description="Find Raspberry Pis on the local network")
    ap.add_argument("--subnet", help="subnet to scan, e.g. 192.168.1.0/24 (default: your own /24)")
    ap.add_argument("--host", default="splitflap", help="hostname to try first (default: splitflap)")
    args = ap.parse_args()

    # 1. Try the hostname directly
    for name in (args.host, args.host + ".local"):
        try:
            ip = socket.gethostbyname(name)
            print(f"Hostname {name} resolves to {ip}")
            break
        except OSError:
            pass
    else:
        print(f"Hostname {args.host}(.local) didn't resolve; scanning instead.")

    # 2. Ping sweep to fill the ARP table
    subnet = ipaddress.ip_network(args.subnet or f"{own_ip()}/24", strict=False)
    hosts = list(subnet.hosts())
    print(f"Scanning {subnet} ({len(hosts)} addresses), this takes a few seconds...")
    with ThreadPoolExecutor(max_workers=64) as pool:
        list(pool.map(ping, hosts))

    # 3. Pick out Raspberry Pi MAC addresses
    pis = []
    for ip, mac in arp_table().items():
        if ipaddress.ip_address(ip) in subnet and mac[:8] in PI_OUIS:
            pis.append((ip, mac))

    if not pis:
        print("\nNo Raspberry Pis found.")
        print("Check the Pi is powered and on this network, or try --subnet.")
        print("(The scan can't see the machine it runs on, or devices on another VLAN.)")
        return

    # 4. Report, with SSH and piz-marquee checks
    pis.sort(key=lambda p: ipaddress.ip_address(p[0]))
    print(f"\nFound {len(pis)} Raspberry Pi(s):\n")
    print(f"{'IP address':<16} {'MAC address':<18} {'SSH':<4} {'piz-marquee':<10} Hostname")
    for ip, mac in pis:
        ssh = "yes" if port_open(ip, 22) else "-"
        fb = "yes" if port_open(ip, 8080) else "-"
        print(f"{ip:<16} {mac:<18} {ssh:<4} {fb:<10} {hostname_of(ip)}")
        if fb == "yes":
            print(f"{'':<16} admin page: http://{ip}:8080/admin")


if __name__ == "__main__":
    main()
