"""The network backend, for real, against the hwsim lab (as root: polkit
is checked separately through the UI)."""
import subprocess
import sys
import time

sys.path.insert(0, "/usr/lib/bigforlinx/home")
from bigforlinx_home import network as nw
from PySide6.QtCore import QCoreApplication, QTimer

app = QCoreApplication([])
n = nw.NetworkSettings()
def saved(): return sorted(s["ssid"] for s in n._read_state()["saved"])
def ok(label, cond, extra=""): print(("PASS " if cond else "FAIL ") + label, extra, flush=True)
subprocess.run(["nmcli", "radio", "wifi", "on"], check=False); time.sleep(6)
for s in ("BF-Aberta", "BF-WPA2", "BF-WPA3"):
    subprocess.run(["nmcli", "connection", "delete", s], check=False, capture_output=True)
st = n._read_state(rescan=True)
ok("scan finds the 3 lab networks", {x["ssid"] for x in st["networks"]} >= {"BF-Aberta", "BF-WPA2", "BF-WPA3"},
   [(x["ssid"], x["kind"], x["band"]) for x in st["networks"]])
r = n._connect("BF-WPA3", "senhaerrada1", "sae", False, "", "peap")
ok("wrong WPA3 password refused", not r["connected"], r.get("message"))
ok("wrong password not kept", "BF-WPA3" not in saved())
r = n._connect("BF-WPA3", "wpa3-teste-456", "sae", False, "", "peap")
ok("WPA3 (SAE) connects", r["connected"], r.get("message", ""))
r = n._connect("BF-WPA2", "senha-teste-123", "wpa-psk", False, "", "peap")
ok("WPA2 connects", r["connected"], r.get("message", ""))
r = n._connect("BF-Aberta", "", "", False, "", "peap")
ok("open network connects", r["connected"], r.get("message", ""))
r = n._connect("BF-WPA2", "", "wpa-psk", False, "", "peap")
ok("saved network reconnects with its stored password", r["connected"], r.get("message", ""))
uuid = next(s["uuid"] for s in n._read_state()["saved"] if s["ssid"] == "BF-WPA2")
cfg = n.details(uuid)
ok("details read", cfg["wifi"] and cfg["ipv4"] == "auto", cfg)
cfg.update(ipv4="manual", address="10.77.1.200", prefix="255.255.255.0", gateway="10.77.1.1", dns="9.9.9.9, 1.1.1.1", onlyMyDns=True)
ok("settings valid", nw.validate(cfg) == "", nw.validate(cfg))
n.save(uuid, cfg)
QTimer.singleShot(25000, app.quit); app.exec()
dev = subprocess.run(["nmcli", "-t", "-f", "IP4.ADDRESS,IP4.GATEWAY,IP4.DNS", "device", "show", "wlan3"], check=False, capture_output=True, text=True).stdout
ok("fixed IP applied", "10.77.1.200/24" in dev and "10.77.1.1" in dev and "9.9.9.9" in dev, dev.replace("\n", " "))
back = n.details(uuid)
ok("read back", back["ipv4"] == "manual" and back["address"] == "10.77.1.200" and back["prefix"] == "24", back)
back.update(ipv4="auto", dns="", onlyMyDns=False)
n.save(uuid, back)
QTimer.singleShot(25000, app.quit); app.exec()
dev = subprocess.run(["nmcli", "-t", "-f", "IP4.ADDRESS", "device", "show", "wlan3"], check=False, capture_output=True, text=True).stdout
ok("back to DHCP", "10.77.1.200" not in dev and "10.77.1." in dev, dev.strip())
n.forget(uuid)
QTimer.singleShot(4000, app.quit); app.exec()
ok("forget", "BF-WPA2" not in saved(), saved())
