"""
LANtern — persistence & trust logic (the 'smart' part).

Keeps a small JSON file next to the app:
  * allow : {device-key: friendly name}   -> the trusted allowlist (baseline)
  * seen  : {device-key: {first,last,ip,hostname}}  -> history for first/last seen

Trust of a device:
  known    (green) -> it's on your allowlist
  new      (amber) -> never seen before this scan
  unknown  (red)   -> seen before but NOT trusted (a lingering stranger)

device-key = MAC when available, else IP.
"""

from __future__ import annotations

import os
import json
import datetime

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lantern_data.json")


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def load() -> dict:
    try:
        with open(DATA_FILE, encoding="utf-8") as fh:
            d = json.load(fh)
            d.setdefault("allow", {})
            d.setdefault("seen", {})
            return d
    except Exception:
        return {"allow": {}, "seen": {}}


def save(data: dict) -> None:
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
    except Exception:
        pass


def key_of(device) -> str:
    return device.mac or device.ip


def is_randomized(mac: str) -> bool:
    """A MAC with the locally-administered bit set (2nd hex nibble 2/6/A/E) is a
    randomised address — typical of phones hiding their real hardware ID."""
    if not mac or len(mac) < 2:
        return False
    return mac[1].lower() in "26ae"


def update_seen(data: dict, devices) -> list:
    """
    Stamp first/last-seen, tag each device with `_new`, and return a list of
    alert tuples (kind, device) for anything new or untrusted.
    """
    now = _now()
    alerts = []
    for d in devices:
        k = key_of(d)
        rec = data["seen"].get(k)
        if rec is None:
            data["seen"][k] = {"first": now, "last": now, "ip": d.ip,
                               "hostname": d.hostname}
            d._new = True
            if k not in data["allow"]:
                alerts.append(("new", d))
        else:
            rec["last"] = now
            rec["ip"] = d.ip
            if d.hostname:
                rec["hostname"] = d.hostname
            d._new = False
            if k not in data["allow"]:
                alerts.append(("unknown", d))
    return alerts


def trust_of(data: dict, device) -> str:
    k = key_of(device)
    if k in data["allow"]:
        return "known"
    if getattr(device, "_new", False):
        return "new"
    return "unknown"


def friendly_name(data: dict, device) -> str:
    return data["allow"].get(key_of(device), "")


def seen_times(data: dict, device):
    rec = data["seen"].get(key_of(device))
    if not rec:
        return ("", "")
    return (rec.get("first", ""), rec.get("last", ""))


def allow(data: dict, key: str, name: str = "") -> None:
    data["allow"][key] = name or "trusted"


def forget(data: dict, key: str) -> None:
    data["allow"].pop(key, None)
