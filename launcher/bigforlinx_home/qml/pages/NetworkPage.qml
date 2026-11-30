// SPDX-License-Identifier: GPL-3.0-or-later
// Settings > Network and Wi-Fi: the networks around and how to join them
// (password, hidden network, enterprise PEAP/TTLS), saved networks, the
// Wi-Fi country, and every connection's settings - Wi-Fi or cable: connect
// automatically, DHCP or a fixed IP (address, mask, gateway), DNS, IPv6,
// MTU, private MAC. Backend: network.py (NetworkManager).
import QtQuick
import ".."
import "../components"

FocusScope {
    id: page
    property string view: "main"      // main | saved | country | settings | edit | password | hidden | enterprise
    readonly property bool textEntry: view === "edit" || view === "password" || view === "hidden" || view === "enterprise"
    property string pageTitle: view === "saved" ? qsTr("Saved networks")
                              : view === "country" ? qsTr("Wi-Fi country")
                              : (view === "settings" || view === "edit") ? (cfg.name || qsTr("Connection settings"))
                              : view === "password" || view === "enterprise" ? joining.ssid
                              : view === "hidden" ? qsTr("Hidden network")
                              : qsTr("Network and Wi-Fi")
    property var hints: textEntry ? [{btn: "A", text: qsTr("Type")}, {btn: "B", text: qsTr("Erase / back")},
                                     {btn: "MENU", text: qsTr("OK")}]
                                  : [{btn: "A", text: qsTr("Open")}, {btn: "B", text: qsTr("Back")}]
    focus: true

    property var joining: ({})        // the network being joined
    property var cfg: ({})            // the connection being edited
    property string editKey: ""
    property string eap: "peap"
    property bool askForget: false

    Component.onCompleted: { network.setActive(true); list.forceActiveFocus() }
    Component.onDestruction: network.setActive(false)

    Connections {
        target: network
        function onConnectDone(ok, message) {
            if (ok) page.show("main")
            else if (form.visible) { form.status = ""; form.error = message; sounds.back() }
        }
    }

    property int editReturn: 0        // the row edited: focus goes back to it
    function show(v) {
        const fromEdit = view === "edit" && v === "settings"
        view = v
        askForget = false
        if (textEntry) Qt.callLater(() => { form.clear(); form.forceActiveFocus() })
        else {
            list.currentIndex = 0
            list.forceActiveFocus()
            if (fromEdit) Qt.callLater(() => { list.sync(); list.currentIndex = page.editReturn })
        }
    }
    function handleBack() {
        if (view === "edit") { show("settings"); return true }
        if (view === "settings" && cfg.fromSaved) { show("saved"); return true }
        if (view !== "main") { show("main"); return true }
        return false
    }

    readonly property var countryNames: ({
        BR: qsTr("Brazil"), PT: qsTr("Portugal"), US: qsTr("United States"), AR: qsTr("Argentina"),
        CL: qsTr("Chile"), CO: qsTr("Colombia"), MX: qsTr("Mexico"), PE: qsTr("Peru"), PY: qsTr("Paraguay"),
        UY: qsTr("Uruguay"), BO: qsTr("Bolivia"), VE: qsTr("Venezuela"), EC: qsTr("Ecuador"), ES: qsTr("Spain"),
        FR: qsTr("France"), DE: qsTr("Germany"), IT: qsTr("Italy"), GB: qsTr("United Kingdom"),
        CA: qsTr("Canada"), JP: qsTr("Japan"), AO: qsTr("Angola"), MZ: qsTr("Mozambique"), "00": qsTr("World (limited)")
    })
    function countryLabel(c) { return c ? (countryNames[c] || c) + " (" + c + ")" : qsTr("Not set") }
    function securityLabel(n) {
        if (n.kind === "") return qsTr("Open")
        if (n.kind === "wpa-eap") return qsTr("Enterprise (802.1X)")
        if (n.kind === "wep") return qsTr("WEP (not supported)")
        return n.security
    }
    function barsText(b) { return "▂▄▆█".substring(0, b) + "    ".substring(b) }
    function onOff(v) { return v ? qsTr("On") : qsTr("Off") }
    function problemText(p) {
        switch (p) {
        case "address": return qsTr("Invalid IP address")
        case "mask": return qsTr("Invalid mask (e.g. 255.255.255.0 or 24)")
        case "gateway": return qsTr("The gateway must be on the same network as the IP")
        case "dns": return qsTr("Invalid DNS server")
        case "dns-needed": return qsTr("With a fixed IP, type at least one DNS server")
        case "mtu": return qsTr("MTU between 576 and 9000, or empty for automatic")
        }
        return p
    }
    function maskLabel(p) {
        const n = parseInt(p)
        if (isNaN(n) || n < 0 || n > 32) return p
        const parts = []
        for (let i = 0; i < 4; i++) {
            const bits = Math.max(0, Math.min(8, n - i * 8))
            parts.push(256 - Math.pow(2, 8 - bits))
        }
        return parts.join(".") + " (/" + n + ")"
    }
    function openSettings(uuid, fromSaved) {
        if (!uuid) return
        const d = network.details(uuid)
        d.fromSaved = fromSaved
        cfg = d
        show("settings")
    }
    function setCfg(key, value) { const c = Object.assign({}, cfg); c[key] = value; cfg = c }

    // ---- the rows of each list view ----
    readonly property var rows: {
        const out = []
        if (view === "main") {
            if (!network.available) {
                out.push({kind: "none", icon: "info", title: qsTr("NetworkManager is not running"), subtitle: "", value: ""})
                return out
            }
            if (network.wifiAvailable) {
                out.push({kind: "wifi", icon: "wifi", title: qsTr("Wi-Fi"), value: onOff(network.wifiEnabled),
                          subtitle: network.wifiEnabled ? qsTr("A turns it off") : qsTr("A turns it on")})
            } else {
                out.push({kind: "none", icon: "wifi", title: qsTr("No Wi-Fi adapter"),
                          subtitle: qsTr("Connect a USB Wi-Fi adapter supported by Linux; the cable works below."), value: ""})
            }
            for (const d of network.devices) {
                if (d.state !== "connected" || d.type !== "wifi") continue   // cables: their own rows below
                out.push({kind: "active", icon: d.type === "wifi" ? "wifi" : "ethernet",
                          title: (d.type === "wifi" ? qsTr("Connected to %1") : qsTr("Cable: %1")).arg(d.connection),
                          subtitle: qsTr("IP %1 · gateway %2 · DNS %3").arg(d.ip || "-").arg(d.gateway || "-").arg(d.dns || "-"),
                          value: qsTr("Settings"), data: d})
                if (d.type === "wifi")
                    out.push({kind: "disconnect", icon: "power", title: "    " + qsTr("Disconnect"), subtitle: "", value: "", data: d})
            }
            if (network.wifiAvailable && network.wifiEnabled) {
                for (const n of network.networks) {
                    if (n.inUse) continue
                    out.push({kind: "net", icon: "wifi", title: n.ssid,
                              subtitle: [securityLabel(n), n.band, qsTr("channel %1").arg(n.channel)]
                                        .concat(n.saved ? [qsTr("saved")] : []).filter(x => x).join(" · "),
                              value: barsText(n.bars) + "  " + n.signal + "%", data: n})
                }
                if (network.networks.length === 0)
                    out.push({kind: "none", icon: "search", title: network.busy ? qsTr("Looking for networks…") : qsTr("No network found"), subtitle: "", value: ""})
                out.push({kind: "scan", icon: "refresh", title: qsTr("Look for networks again"), value: network.busy ? qsTr("…") : "", subtitle: ""})
                out.push({kind: "hidden", icon: "lock", title: qsTr("Join a hidden network"), subtitle: qsTr("A network that does not show its name"), value: ""})
            }
            if (network.wifiAvailable) {
                out.push({kind: "saved", icon: "star", title: qsTr("Saved networks"), value: network.saved.length + "", subtitle: ""})
                out.push({kind: "country", icon: "language", title: qsTr("Wi-Fi country"), value: countryLabel(network.country),
                          subtitle: qsTr("Which channels the Wi-Fi may use (5 GHz networks need it)")})
            }
            for (const d of network.devices) {
                if (d.type !== "ethernet") continue
                out.push({kind: "wired", icon: "ethernet", title: qsTr("Cable (%1)").arg(d.device),
                          subtitle: d.state === "connected" ? qsTr("Connected · %1").arg(d.ip) : qsTr("No cable connected"),
                          value: qsTr("Settings"), data: d})
            }
        } else if (view === "saved") {
            for (const s of network.saved)
                out.push({kind: "savedNet", icon: "wifi", title: s.ssid,
                          subtitle: (s.active ? qsTr("connected") : "") + (s.autoconnect ? "" : (s.active ? " · " : "") + qsTr("does not connect by itself")),
                          value: qsTr("Settings"), data: s})
            if (network.saved.length === 0)
                out.push({kind: "none", icon: "info", title: qsTr("No saved network"), subtitle: "", value: ""})
        } else if (view === "country") {
            for (const c of network.countries)
                out.push({kind: "countryItem", icon: c === network.country ? "star-filled" : "language",
                          title: countryLabel(c), subtitle: "", value: c === network.country ? qsTr("current") : "", data: c})
        } else if (view === "settings") {
            const c = cfg
            out.push({kind: "toggle", key: "autoconnect", icon: "refresh", title: qsTr("Connect automatically"), value: onOff(c.autoconnect), subtitle: ""})
            out.push({kind: "toggle", key: "ipv4", icon: "ethernet", title: qsTr("IP address (IPv4)"),
                      value: c.ipv4 === "manual" ? qsTr("Fixed (manual)") : qsTr("Automatic (DHCP)"),
                      subtitle: c.ipv4 === "manual" ? "" : qsTr("A switches to a fixed IP")})
            if (c.ipv4 === "manual") {
                out.push({kind: "edit", key: "address", icon: "info", title: "    " + qsTr("IP address"), value: c.address || qsTr("type"), subtitle: ""})
                out.push({kind: "edit", key: "prefix", icon: "info", title: "    " + qsTr("Mask"), value: maskLabel(c.prefix), subtitle: ""})
                out.push({kind: "edit", key: "gateway", icon: "info", title: "    " + qsTr("Gateway (router)"), value: c.gateway || qsTr("none"), subtitle: ""})
            }
            out.push({kind: "edit", key: "dns", icon: "search", title: qsTr("DNS servers"),
                      value: c.dns || qsTr("From the router"), subtitle: qsTr("e.g. 1.1.1.1, 8.8.8.8")})
            if (c.dns)
                out.push({kind: "toggle", key: "onlyMyDns", icon: "lock", title: "    " + qsTr("Use only these DNS servers"),
                          value: onOff(c.onlyMyDns), subtitle: c.onlyMyDns ? "" : qsTr("They are added to the router's")})
            out.push({kind: "toggle", key: "ipv6", icon: "ethernet", title: qsTr("IPv6"), value: onOff(c.ipv6), subtitle: ""})
            out.push({kind: "edit", key: "mtu", icon: "chart", title: qsTr("MTU"), value: c.mtu || qsTr("Automatic"), subtitle: ""})
            if (c.wifi)
                out.push({kind: "toggle", key: "privateMac", icon: "lock", title: qsTr("Private MAC address"), value: onOff(c.privateMac),
                          subtitle: qsTr("A different address for this network")})
            out.push({kind: "save", icon: "star-filled", title: qsTr("Save and apply"), subtitle: "", value: ""})
            out.push({kind: "defaults", icon: "refresh", title: qsTr("Back to automatic (DHCP, router's DNS)"), subtitle: "", value: ""})
            if (c.wifi)
                out.push({kind: "forget", icon: "power", title: askForget ? qsTr("Press A again to forget %1").arg(c.ssid) : qsTr("Forget this network"),
                          subtitle: "", value: ""})
        }
        return out
    }

    function step(r, dir) {
        if (r.kind !== "toggle") return
        if (r.key === "ipv4") setCfg("ipv4", cfg.ipv4 === "manual" ? "auto" : "manual")
        else setCfg(r.key, !cfg[r.key])
    }
    function activate(r) {
        switch (r.kind) {
        case "wifi": network.setWifiEnabled(!network.wifiEnabled); break
        case "active": openSettings(r.data.uuid, false); break
        case "disconnect": network.disconnect(r.data.device); break
        case "net":
            joining = r.data
            if (r.data.kind === "wep") { home.toast("warn", qsTr("WEP networks are not supported (insecure since 2004): switch the router to WPA2 or WPA3")); break }
            if (r.data.saved || r.data.kind === "") network.connectTo(r.data.ssid, "", r.data.kind, false, "", "")
            else show(r.data.kind === "wpa-eap" ? "enterprise" : "password")
            break
        case "scan": network.scan(); break
        case "hidden": joining = {ssid: "", kind: ""}; show("hidden"); break
        case "saved": show("saved"); break
        case "country": show("country"); break
        case "countryItem": network.setCountry(r.data); show("main"); break
        case "wired": openSettings(network.ensureWired(r.data.device), false); break
        case "savedNet": openSettings(r.data.uuid, true); break
        case "toggle": step(r, 1); break
        case "edit": editKey = r.key; editReturn = list.currentIndex; show("edit"); break
        case "defaults":
            cfg = Object.assign({}, cfg, {ipv4: "auto", dns: "", onlyMyDns: false, ipv6: true, mtu: ""})
            break
        case "save": {
            const p = network.check(cfg.uuid, cfg)
            if (p) { home.toast("warn", problemText(p)); break }
            network.save(cfg.uuid, cfg)
            show(cfg.fromSaved ? "saved" : "main")
            break
        }
        case "forget":
            if (!askForget) { askForget = true; break }
            network.forget(cfg.uuid)
            show(cfg.fromSaved ? "saved" : "main")
            break
        }
    }

    StableListView {
        id: list
        visible: !page.textEntry
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(20); bottomMargin: Theme.px(20) }
        spacing: Theme.px(10)
        clip: true
        focus: !page.textEntry
        rows: page.rows
        keyNavigationEnabled: true
        highlightMoveDuration: Theme.normal
        // a confirmation (forget) never survives the focus moving away
        onCurrentIndexChanged: page.askForget = false
        delegate: ListRow {
            width: list.width
            icon: modelData.icon
            title: modelData.title
            subtitle: modelData.subtitle || ""
            value: modelData.value || ""
            valueColor: modelData.kind === "net" ? Theme.text : Theme.accent
            focus: ListView.isCurrentItem
            onActivated: page.activate(modelData)
            onStepLeft: page.step(modelData, -1)
            onStepRight: page.step(modelData, 1)
            MouseArea { anchors.fill: parent; onClicked: { list.currentIndex = index; page.activate(modelData) } }
        }
    }

    // ---- text entry (password, hidden network, enterprise, one setting) ----
    Column {
        visible: page.textEntry
        anchors { top: parent.top; topMargin: Theme.px(10); horizontalCenter: parent.horizontalCenter }
        spacing: Theme.px(18)
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            width: Theme.px(1100)
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            color: Theme.textDim; font.pixelSize: Theme.fontBody
            text: page.view === "password" ? qsTr("Password of %1 (%2). SELECT shows what you type.").arg(page.joining.ssid || "").arg(page.joining.security || "")
                : page.view === "hidden" ? qsTr("Type the exact name of the network and its password (leave the password empty for an open network).")
                : page.view === "enterprise" ? qsTr("Enterprise network: your user and password (method %1; LB/RB switch between PEAP and TTLS).").arg(page.eap.toUpperCase())
                : page.editKey === "dns" ? qsTr("One or more DNS servers, separated by commas (IPv4 or IPv6). Empty: the router's.")
                : page.editKey === "prefix" ? qsTr("The mask, as 255.255.255.0 or as 24.")
                : page.editKey === "mtu" ? qsTr("Packet size: leave empty for automatic (1500 on most networks).")
                : qsTr("Type the value.")
        }
        EntryForm {
            id: form
            focus: page.textEntry
            width: Theme.px(1300)
            Keys.onPressed: (e) => {
                if (page.view === "enterprise" && (e.key === Qt.Key_PageUp || e.key === Qt.Key_PageDown)) {
                    page.eap = page.eap === "peap" ? "ttls" : "peap"; e.accepted = true
                }
            }
            fields: page.view === "password" ? [{label: qsTr("Password"), secret: true}]
                  : page.view === "hidden" ? [{label: qsTr("Network name (SSID)")}, {label: qsTr("Password"), secret: true}]
                  : page.view === "enterprise" ? [{label: qsTr("User"), text: ""}, {label: qsTr("Password"), secret: true}]
                  : [{label: page.editKey === "address" ? qsTr("IP address") : page.editKey === "prefix" ? qsTr("Mask")
                            : page.editKey === "gateway" ? qsTr("Gateway") : page.editKey === "dns" ? qsTr("DNS servers") : qsTr("MTU"),
                      text: page.editKey === "prefix" ? (page.cfg.prefix || "") : (page.cfg[page.editKey] || ""),
                      placeholder: page.editKey === "address" ? "192.168.0.50" : page.editKey === "prefix" ? "255.255.255.0"
                                 : page.editKey === "gateway" ? "192.168.0.1" : page.editKey === "dns" ? "1.1.1.1, 8.8.8.8" : "1500"}]
            allowSpace: page.view !== "edit" || page.editKey === "dns"
            charFilter: page.view === "edit" ? (page.editKey === "mtu" ? /[0-9]/ : /[0-9a-fA-F.:,\/ ]/) : null
            okLabel: page.view === "edit" ? qsTr("OK") : qsTr("Connect")
            onSubmitted: (v) => {
                if (page.view === "password") {
                    if ((v[0] || "").length < 8 && page.joining.kind !== "") { form.error = qsTr("WPA passwords have at least 8 characters"); sounds.back(); return }
                    form.status = qsTr("Connecting… (up to 45 s)")
                    network.connectTo(page.joining.ssid, v[0], page.joining.kind, false, "", "")
                } else if (page.view === "hidden") {
                    const ssid = (v[0] || "").trim()
                    if (!ssid) { form.error = qsTr("Type the network name"); sounds.back(); return }
                    form.status = qsTr("Connecting… (up to 45 s)")
                    network.connectTo(ssid, v[1] || "", "", true, "", "")  // WPA2, then WPA3
                } else if (page.view === "enterprise") {
                    if (!(v[0] || "").trim()) { form.error = qsTr("Type your user"); sounds.back(); return }
                    form.status = qsTr("Connecting… (up to 45 s)")
                    network.connectTo(page.joining.ssid, v[1] || "", "wpa-eap", false, v[0].trim(), page.eap)
                } else {
                    const value = (v[0] || "").trim()
                    const c = Object.assign({}, page.cfg)
                    c[page.editKey] = value
                    // check just this field (the others may still be empty)
                    const field = {address: "address", prefix: "mask", gateway: "gateway", dns: "dns", mtu: "mtu"}[page.editKey]
                    const probe = Object.assign({}, c, {ipv4: field === "dns" || field === "mtu" ? "auto" : "manual",
                                                        dns: field === "dns" ? value : "1.1.1.1"})
                    if (value && network.check(c.uuid, probe) === field) { form.error = page.problemText(field); sounds.back(); return }
                    page.cfg = c
                    page.show("settings")
                }
            }
            onCancelled: page.handleBack()
        }
    }
}
