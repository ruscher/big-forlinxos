// SPDX-License-Identifier: GPL-3.0-or-later
// Big Remote Play: one text entry with the TV keyboard - the administrator
// password for a privileged step, or a ZeroTier network ID.
import QtQuick
import ".."
import "../components"

FocusScope {
    id: page
    property string mode: "password"            // "password" | "zerotier" | "pin"
    property string device: ""                  // pin: the device that is pairing
    property string address: ""
    readonly property bool pinEntry: mode === "pin"
    property string pageTitle: mode === "password" ? qsTr("Administrator password")
                             : mode === "pin" ? qsTr("Pair a device") : qsTr("Join a ZeroTier network")
    readonly property bool textEntry: true      // Main.qml: B erases instead of going back
    property var hints: [{btn: "A", text: qsTr("Type")}, {btn: "B", text: qsTr("Erase / back")},
                         {btn: "MENU", text: qsTr("OK")}]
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
                  : [{label: qsTr("Network ID"), placeholder: "8056c2e21c000001"}]
            lowercase: page.mode === "zerotier"
            allowSpace: page.mode === "password"
            charFilter: page.mode === "zerotier" ? /[0-9a-fA-F]/ : page.mode === "pin" ? /[0-9]/ : null
            okLabel: page.mode === "password" ? qsTr("Continue") : page.mode === "pin" ? qsTr("Pair") : qsTr("Join")
            onSubmitted: (v) => {
                const text = (v[0] || "").trim()
                if (!text) { sounds.back(); return }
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
