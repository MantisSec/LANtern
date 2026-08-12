"""
LANtern — the network scanner (the 'brain').

Discovers devices on your local subnet WITHOUT admin rights:
  1. work out your IPv4 + subnet + default gateway
  2. concurrent ping sweep  -> wakes hosts and fills the OS ARP cache
  3. read the ARP cache      -> IP -> MAC for everyone who answered
  4. enrich each device      -> vendor (OUI), hostname, open ports, type guess

Cross-platform: Windows + Linux (+ macOS). Pure standard library + oui.py.

Responsible use: scan only networks you own or are authorised to test.
"""

from __future__ import annotations

import re
import socket
import platform
import subprocess
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, as_completed

import oui

IS_WIN = platform.system().lower().startswith("win")

# ports we probe to help guess what a device is
PROBE_PORTS = [22, 80, 443, 139, 445, 554, 631, 9100, 8009, 8080, 62078]
PORT_HINT = {
    22: "SSH", 80: "HTTP", 443: "HTTPS", 139: "NetBIOS", 445: "SMB",
    554: "RTSP", 631: "IPP", 9100: "JetDirect", 8009: "Chromecast",
    8080: "HTTP-alt", 62078: "iPhone-sync",
}


@dataclass
class Device:
    ip: str
    mac: str = ""
    vendor: str = ""
    hostname: str = ""
    dtype: str = "unknown"        # laptop / mobile / pc / printer / tv / camera / router / iot
    ports: list = field(default_factory=list)
    is_gateway: bool = False

    @property
    def key(self) -> str:
        return self.mac or self.ip


# ---- network facts ---------------------------------------------------------

def local_ipv4() -> str:
    """Our own LAN IP (via a UDP socket that never actually sends)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def default_gateway() -> str:
    """Best-effort default gateway; falls back to x.x.x.1."""
    try:
        if IS_WIN:
            out = subprocess.run(["ipconfig"], capture_output=True, text=True,
                                 timeout=5).stdout
            m = re.findall(r"Default Gateway[ .]*:\s*([0-9]+(?:\.[0-9]+){3})", out)
            if m:
                return m[-1]
        else:
            out = subprocess.run(["ip", "route"], capture_output=True, text=True,
                                 timeout=5).stdout
            m = re.search(r"default via ([0-9]+(?:\.[0-9]+){3})", out)
            if m:
                return m.group(1)
    except Exception:
        pass
    ip = local_ipv4()
    return ip.rsplit(".", 1)[0] + ".1"


def subnet_hosts(local_ip: str) -> list[str]:
    """All /24 host addresses for our subnet (skip network + broadcast)."""
    base = local_ip.rsplit(".", 1)[0]
    return [f"{base}.{i}" for i in range(1, 255)]


# ---- primitives ------------------------------------------------------------

def ping(ip: str, timeout_ms: int = 600) -> bool:
    if IS_WIN:
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), ip]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, timeout_ms // 1000)), ip]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout_ms / 1000 + 1)
        return r.returncode == 0
    except Exception:
        return False


_MAC_RE = re.compile(r"([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}")
_IP_RE = re.compile(r"[0-9]+(?:\.[0-9]+){3}")


def _norm_mac(mac: str) -> str:
    return mac.replace("-", ":").lower()


def read_arp() -> dict[str, str]:
    """Parse the OS ARP cache -> {ip: mac}. Works on Windows and Linux."""
    table: dict[str, str] = {}
    try:
        out = subprocess.run(["arp", "-a"], capture_output=True, text=True,
                             timeout=6).stdout
    except Exception:
        return table
    for line in out.splitlines():
        ipm = _IP_RE.search(line)
        macm = _MAC_RE.search(line)
        if ipm and macm:
            mac = _norm_mac(macm.group(0))
            if mac not in ("ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00"):
                table[ipm.group(0)] = mac
    return table


def resolve_hostname(ip: str) -> str:
    try:
        socket.setdefaulttimeout(1.0)
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return ""


def scan_ports(ip: str, ports=PROBE_PORTS, timeout: float = 0.4) -> list[int]:
    open_ports = []
    for p in ports:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            if s.connect_ex((ip, p)) == 0:
                open_ports.append(p)
        except Exception:
            pass
        finally:
            s.close()
    return open_ports


# ---- device typing ---------------------------------------------------------

def guess_type(vendor: str, hostname: str, ports: list[int], is_gateway: bool) -> str:
    if is_gateway:
        return "router"
    v, h = vendor.lower(), hostname.lower()
    if 9100 in ports or 631 in ports or any(x in v for x in ("brother", "epson", "hp", "xerox")):
        return "printer"
    if 554 in ports or any(x in v for x in ("camera", "dahua", "hikvision")):
        return "camera"
    if 8009 in ports or any(x in v for x in ("roku", "vizio", "sonos", "sony")) or "tv" in h:
        return "tv"
    if 62078 in ports or any(x in v for x in ("apple", "samsung", "xiaomi", "huawei", "oneplus")):
        # apple/samsung could be laptop too; refine by ports
        if 445 in ports or 139 in ports:
            return "pc"
        return "mobile"
    if any(x in v for x in ("raspberry", "amazon", "google", "nest", "ip-camera")):
        return "iot"
    if 445 in ports or 139 in ports or "windows" in h or "desktop" in h or "pc" in h:
        return "pc"
    if 22 in ports:
        return "laptop"
    return "unknown"


# ---- the scan --------------------------------------------------------------

def scan(on_device=None, on_progress=None, do_ports=True,
         ping_workers=80, enrich_workers=40) -> dict:
    """
    Full sweep. Calls on_progress(done, total) during the ping phase and
    on_device(Device) as each responding host is enriched.

    Returns {"devices": [...], "gateway": ip, "local_ip": ip}.
    """
    local = local_ipv4()
    gw = default_gateway()
    hosts = subnet_hosts(local)
    total = len(hosts)

    # phase 1 — ping sweep (fills ARP cache)
    alive: set[str] = set()
    with ThreadPoolExecutor(max_workers=ping_workers) as ex:
        futs = {ex.submit(ping, ip): ip for ip in hosts}
        done = 0
        for fut in as_completed(futs):
            ip = futs[fut]
            if fut.result():
                alive.add(ip)
            done += 1
            if on_progress:
                on_progress(done, total)

    # phase 2 — ARP + local IP always count as present
    arp = read_arp()
    present = alive | set(arp.keys()) | {local}
    present = {ip for ip in present if ip.rsplit(".", 1)[0] == local.rsplit(".", 1)[0]}

    # phase 3 — enrich concurrently, emit live
    devices: list[Device] = []

    def enrich(ip: str) -> Device:
        mac = arp.get(ip, "")
        host = resolve_hostname(ip)
        ports = scan_ports(ip) if do_ports else []
        vendor = oui.lookup(mac)
        is_gw = (ip == gw)
        d = Device(ip=ip, mac=mac, vendor=vendor, hostname=host,
                   ports=ports, is_gateway=is_gw)
        d.dtype = guess_type(vendor, host, ports, is_gw)
        return d

    with ThreadPoolExecutor(max_workers=enrich_workers) as ex:
        futs = [ex.submit(enrich, ip) for ip in sorted(present, key=_ip_key)]
        for fut in as_completed(futs):
            d = fut.result()
            devices.append(d)
            if on_device:
                on_device(d)

    devices.sort(key=lambda d: (not d.is_gateway, _ip_key(d.ip)))
    return {"devices": devices, "gateway": gw, "local_ip": local}


def _ip_key(ip: str):
    try:
        return tuple(int(o) for o in ip.split("."))
    except Exception:
        return (999,)
