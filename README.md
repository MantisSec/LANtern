<div align="center">

# 📡 LANtern

### Who's on your network?

*A cross-platform desktop tool that maps your local WiFi/LAN in real time on a
cinematic network radar — the router at the centre, every device orbiting it,
colour-coded by trust. Spot the stranger the moment it connects.*

![python](https://img.shields.io/badge/python-3.9%2B-35e0ff?labelColor=04070f)
![PySide6](https://img.shields.io/badge/GUI-PySide6-35e0ff?labelColor=04070f)
![Windows](https://img.shields.io/badge/Windows-supported-3ad07f?labelColor=04070f)
![Linux](https://img.shields.io/badge/Linux-supported-3ad07f?labelColor=04070f)
![deps](https://img.shields.io/badge/runtime%20deps-1-ffb020?labelColor=04070f)

</div>

---

## What it does

- **📡 Live network radar** — a responsive HTML board: the gateway pulses at the
  centre, devices orbit as nodes, connections animate. Click a node for a
  **Digital Investigation Panel** (IP · MAC · vendor · hostname · open ports ·
  first/last seen).
- **🖥️ Device fingerprinting** — each host is typed from its MAC vendor (OUI),
  hostname and open ports: `router · pc · laptop · mobile · printer · tv ·
  camera · iot`, each with its own icon.
- **🟢🟡🔴 Trust at a glance**
  - **green** — known / trusted (on your allowlist)
  - **amber** — new (never seen before)
  - **red** — unknown (a stranger lingering on your network)
- **🛡️ Baseline & alerts** — the first scan is your baseline. Any new or
  unrecognised device is flagged. Turn on **watch** to rescan every 60 s.
- **🕵️ Detective UI** — a PySide6 window with a live **radar sweep** background,
  translucent glass panels and a device table you can act on.

## No admin required

LANtern discovers devices with a **concurrent ping sweep** (which fills the OS
ARP cache) and then reads that cache — no raw sockets, **no root/administrator**
needed. Works the same on **Windows and Linux**.

## Install & run

```bash
pip install -r requirements.txt
python lantern.py
```

1. **◎ SCAN NETWORK** → watch devices stream in.
2. Select your own devices → **✓ Trust selected** (give them friendly names).
   They turn green; anything you don't trust stays amber/red.
3. **🕸 OPEN MAP** → the full-screen radar opens in your browser.
4. Tick **watch** to keep an eye out — LANtern rescans and re-flags automatically.

## How discovery works

```
1. detect your IPv4, /24 subnet and default gateway
2. ping-sweep all 254 hosts in parallel      -> wakes them, fills ARP cache
3. read `arp -a`                              -> IP -> MAC for every responder
4. enrich each device (concurrently):
     - vendor  from MAC OUI prefix
     - hostname via reverse DNS / mDNS / NetBIOS
     - open ports from a light TCP probe
     - device type from all of the above
```

## Honest limitations

- Sees **only your own subnet** (broadcast domain) — it can't map past the router.
- Device type is a **heuristic**, not a guarantee.
- Modern phones use **MAC randomization**; LANtern labels those `randomized`.
- The bundled OUI table covers common vendors — drop in the full IEEE list for
  total coverage.

## ⚖️ Responsible use

Scan **only** networks you own or are explicitly authorised to test. LANtern
performs standard local discovery (ping + ARP + light TCP probes) against your
own subnet. `lantern_data.json` holds your network's device history — it's
git-ignored; keep it private.

## Project layout

| File | Role |
|------|------|
| `lantern.py` | Desktop GUI — radar background, device table, trust actions |
| `graph.py`   | Live network-radar map (responsive HTML/SVG/JS) |
| `scanner.py` | Discovery engine — ping sweep + ARP + typing (pure stdlib) |
| `store.py`   | Allowlist / baseline / first-last-seen / trust logic |
| `oui.py`     | MAC → vendor lookup table |

## License

MIT

<div align="center">
<sub>📡 &nbsp; your network is a room. LANtern shows you everyone standing in it.</sub>
</div>
