import subprocess
import sys
import time

sys.path.insert(0, "/usr/lib/bigforlinx/home")
from PySide6.QtCore import QCoreApplication

app = QCoreApplication([])
from bigforlinx_home import network as nw

n = nw.NetworkSettings()
subprocess.run(["nmcli", "connection", "delete", "BF-Aberta"], check=False, capture_output=True)
subprocess.run(["nmcli", "device", "wifi", "rescan", "ifname", "wlan3"], check=False, capture_output=True); time.sleep(6)
vis = subprocess.run(["nmcli", "-t", "-f", "SSID", "device", "wifi", "list", "ifname", "wlan3"], check=False, capture_output=True, text=True).stdout.split()
print("BF-Aberta visible:", "BF-Aberta" in vis)
r = n._connect("BF-Aberta", "", "", True, "", "peap"); print("hidden open connects:", r["connected"], r.get("message", ""))
r = n._connect("BF-WPA3", "errada-123", "sae", False, "", "peap"); print("wrong WPA3 message:", r.get("message"))
