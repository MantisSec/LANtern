"""
LANtern — compact MAC OUI (vendor) database.

The first three octets of a MAC address identify the hardware vendor. The full
IEEE registry has ~35k entries; here we ship a curated set of the vendors you
actually meet on a home / office LAN. Unknown prefixes resolve to "".

Extend by dropping more "AA:BB:CC": "Vendor" pairs in, or load the full IEEE
`oui.csv` if you want total coverage.
"""

OUI = {
    # Apple
    "3C:06:30": "Apple", "F0:18:98": "Apple", "A4:83:E7": "Apple",
    "AC:BC:32": "Apple", "D0:81:7A": "Apple", "F4:0F:24": "Apple",
    "88:66:5A": "Apple", "70:56:81": "Apple", "9C:04:EB": "Apple",
    # Samsung
    "00:12:FB": "Samsung", "5C:0A:5B": "Samsung", "8C:77:12": "Samsung",
    "A0:0B:BA": "Samsung", "E8:50:8B": "Samsung", "34:23:87": "Samsung",
    # Google / Nest
    "F4:F5:D8": "Google", "3C:5A:B4": "Google", "DA:A1:19": "Google",
    # Raspberry Pi
    "B8:27:EB": "Raspberry Pi", "DC:A6:32": "Raspberry Pi",
    "E4:5F:01": "Raspberry Pi", "28:CD:C1": "Raspberry Pi",
    # Intel
    "00:1B:77": "Intel", "3C:97:0E": "Intel", "94:65:9C": "Intel",
    "8C:16:45": "Intel", "A0:88:B4": "Intel",
    # Realtek / Azurewave (common in laptops / IoT)
    "52:54:00": "Realtek (virtual)", "00:E0:4C": "Realtek",
    # TP-Link / routers
    "50:C7:BF": "TP-Link", "A4:2B:B0": "TP-Link", "EC:08:6B": "TP-Link",
    "C0:06:C3": "TP-Link",
    # ASUS
    "AC:9E:17": "ASUS", "2C:56:DC": "ASUS", "38:D5:47": "ASUS",
    # Netgear / D-Link / Zyxel
    "A0:63:91": "Netgear", "C0:3F:0E": "Netgear",
    "1C:BD:B9": "D-Link", "00:1C:F0": "D-Link",
    # Huawei / Xiaomi / OnePlus (phones + IoT)
    "00:E0:FC": "Huawei", "48:AD:08": "Huawei",
    "64:09:80": "Xiaomi", "F8:A4:5F": "Xiaomi", "28:6C:07": "Xiaomi",
    "94:65:2D": "OnePlus",
    # Amazon (Echo / Fire)
    "44:65:0D": "Amazon", "F0:81:73": "Amazon", "68:37:E9": "Amazon",
    # Sonos / Roku / smart TV
    "5C:AA:FD": "Sonos", "B8:3E:59": "Roku", "CC:6D:A0": "Roku",
    "D4:9E:3B": "Vizio",
    # Printers
    "00:1B:A9": "Brother", "3C:2A:F4": "Brother",
    "00:00:48": "Epson", "9C:93:4E": "Xerox",
    "00:15:99": "HP", "3C:D9:2B": "HP",
    # Cameras / IoT
    "00:12:12": "IP-camera", "B0:C5:54": "Dahua", "3C:EF:8C": "Hikvision",
    # Microsoft / Sony / Nintendo consoles
    "00:15:5D": "Microsoft (Hyper-V)", "7C:1E:52": "Microsoft",
    "00:1F:A7": "Sony", "98:B6:E9": "Nintendo",
    # VMware / VirtualBox (virtual NICs)
    "00:05:69": "VMware", "00:0C:29": "VMware", "00:50:56": "VMware",
    "08:00:27": "VirtualBox",
}


def lookup(mac: str) -> str:
    """Return the vendor for a MAC address, or '' if unknown."""
    if not mac:
        return ""
    prefix = mac.upper().replace("-", ":")[:8]
    return OUI.get(prefix, "")
