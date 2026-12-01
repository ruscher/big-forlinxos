// SPDX-License-Identifier: GPL-3.0-or-later
// Big Remote Play: text entry with the TV keyboard - the administrator
// password for a privileged step, a ZeroTier network ID, the PIN of a device
// pairing with this console, or a computer typed by hand (address and port).
import QtQuick
import ".."
import "../components"

FocusScope {
    id: page
    property string mode: "password"            // "password" | "zerotier" | "pin" | "host"
    property string device: ""                  // pin: the device that is pairing
    property string address: ""
    readonly property bool pinEntry: mode === "pin"
    property string pageTitle: mode === "password" ? qsTr("Administrator password")
                             : mode === "pin" ? qsTr("Pair a device")
                             : mode === "host" ? qsTr("Add a computer by address") : qsTr("Join a ZeroTier network")
    readonly property bool textEntry: true      // Main.qml: B erases instead of going back
    property var hints: mode === "host"
        ? [{btn: "A", text: qsTr("Type")}, {btn: "B", text: qsTr("Erase / back")}, {btn: "LB/RB", text: qsTr("Field")},
           {btn: "MENU", text: qsTr("OK")}]
        : [{btn: "A", text: qsTr("Type")}, {btn: "B", text: qsTr("Erase / back")}, {btn: "MENU", text: qsTr("OK")}]
    property bool done: false
    focus: true
    Component.onCompleted: form.forceActiveFocus()
    // leaving without OK cancels the action that asked for the password
    Component.onDestruction: if (!done && mode === "password") remoteplay.cancelPassword()

    Column {
        anchors { top: parent.top; topMargin: Theme.px(10); horizontalCenter: parent.horizontalCenter }
        spacing: Theme.px(22)
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            width: Theme.px(1100)
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            color: Theme.textDim; font.pixelSize: Theme.fontBody
            text: page.mode === "pin"
                ? (page.device ? qsTr("%1 wants to see this console (%2).").arg(page.device).arg(page.address) + " " : "")
                  + qsTr("Type the 4-digit PIN that Moonlight shows on that device. Only pair devices you know.")
                : page.mode === "host"
                ? qsTr("For a PC the search does not find (another network, Tailscale, a VPN). Type its IPv4 (192.168.0.10), IPv6 (fd7a::1) or name; the port is only needed if Sunshine does not use the default 47989. Moonlight then shows a PIN: type it on the PC, in Sunshine's web page (PIN tab).")
                : page.mode === "password"
                ? qsTr("This step changes system settings (it turns a private-network service on or lets this console manage it). Type the administrator password; it is used for this step only and is not stored.")
                : qsTr("The network ID has 16 characters (0-9 and a-f). It is on the network's page at my.zerotier.com, or ask the friend who manages it. After joining, the network's administrator may need to approve this console.")
        }
        EntryForm {
            id: form
            focus: true
            width: Theme.px(1300)
            fields: page.mode === "password" ? [{label: qsTr("Administrator password"), secret: true}]
                  : page.mode === "pin" ? [{label: qsTr("PIN"), placeholder: "1234"}]
                  : page.mode === "host" ? [{label: qsTr("Address (IPv4, IPv6 or name)"), placeholder: "192.168.0.10"},
                                            {label: qsTr("Port (optional)"), placeholder: "47989"}]
                  : [{label: qsTr("Network ID"), placeholder: "8056c2e21c000001"}]
            lowercase: page.mode === "zerotier" || page.mode === "host"
            allowSpace: page.mode === "password"
            charFilter: page.mode === "zerotier" ? /[0-9a-fA-F]/ : page.mode === "pin" ? /[0-9]/
                      : page.mode === "host" ? /[0-9A-Za-z.:%_\[\]-]/ : null
            okLabel: page.mode === "password" ? qsTr("Continue") : (page.mode === "pin" || page.mode === "host") ? qsTr("Pair") : qsTr("Join")
            onSubmitted: (v) => {
                const text = (v[0] || "").trim()
                if (!text) { sounds.back(); return }
                if (page.mode === "host") {
                    const err = home.addHost(text, (v[1] || "").trim())
                    if (err) { form.error = err; sounds.back(); return }
                    page.done = true
                    win.back()
                    return
                }
                if (page.mode === "zerotier" && !/^[0-9a-f]{16}$/.test(text.toLowerCase())) {
                    form.error = qsTr("A network ID has exactly 16 characters (0-9, a-f)")
                    sounds.back(); return
                }
                if (page.mode === "pin" && !/^[0-9]{4}$/.test(text)) {
                    form.error = qsTr("The PIN has 4 digits")
                    sounds.back(); return
                }
                page.done = true
                if (page.mode === "pin") share.sendPin(text)
                else if (page.mode === "password") remoteplay.retryWithPassword(text)
                else remoteplay.zerotierJoin(text.toLowerCase())
                win.back()
            }
            onCancelled: win.back()
        }
    }
}
