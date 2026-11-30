#!/bin/bash
# Wi-Fi test lab on the board: 3 access points (mac80211_hwsim) in their own
# network namespace with DHCP, and one radio left to NetworkManager.
set -e
cmd=${1:-up}
if [ "$cmd" = down ]; then
	sudo pkill -f "hostapd -B /tmp/bfap" || true; sudo pkill -f "dnsmasq.*bfap" || true
	sudo ip netns del ap 2>/dev/null || true; sudo rmmod mac80211_hwsim 2>/dev/null || true
	exit 0
fi
sudo pacman -S --needed --noconfirm dnsmasq >/dev/null
sudo rmmod mac80211_hwsim 2>/dev/null || true
sudo modprobe mac80211_hwsim radios=4
sudo iw reg set BR
sleep 2
sudo ip netns add ap 2>/dev/null || true
for i in 0 1 2; do
	phy=$(cat /sys/class/net/wlan$i/phy80211/name)
	sudo iw phy "$phy" set netns name ap
done
ap() { sudo ip netns exec ap "$@"; }
mk() { # iface ssid extra-config subnet
	printf "interface=%s\ndriver=nl80211\ncountry_code=BR\nssid=%s\n%s\n" "$1" "$2" "$3" | sudo tee /tmp/bfap-$1.conf >/dev/null
	ap ip link set "$1" up
	ap ip addr add "10.77.$4.1/24" dev "$1"
	ap hostapd -B /tmp/bfap-$1.conf >/dev/null
	ap dnsmasq --conf-file=/dev/null --interface="$1" --bind-interfaces --dhcp-range="10.77.$4.50,10.77.$4.99,12h" \
		--dhcp-option=6,10.77.$4.1 --pid-file=/run/bfap-dnsmasq-$1.pid --no-resolv
}
mk wlan0 BF-WPA2 $'hw_mode=a\nchannel=36\nwpa=2\nwpa_key_mgmt=WPA-PSK\nrsn_pairwise=CCMP\nwpa_passphrase=senha-teste-123' 1
mk wlan1 BF-Aberta $'hw_mode=g\nchannel=6' 2
mk wlan2 BF-WPA3 $'hw_mode=g\nchannel=11\nwpa=2\nwpa_key_mgmt=SAE\nrsn_pairwise=CCMP\nieee80211w=2\nsae_password=wpa3-teste-456' 3
echo "lab up: $(ap iw dev | grep -c ssid) APs; client: $(cd /sys/class/net && echo wlan*)"
