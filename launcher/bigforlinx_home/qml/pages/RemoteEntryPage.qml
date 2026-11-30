// SPDX-License-Identifier: GPL-3.0-or-later
// Big Remote Play: one text entry with the TV keyboard - the administrator
// password for a privileged step, or a ZeroTier network ID.
import QtQuick
import ".."
import "../components"

FocusScope {
    id: page
    property string mode: "password"            // "password" | "zerotier"
    property string pageTitle: mode === "password" ? qsTr("Administrator password") : qsTr("Join a ZeroTier network")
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
            text: page.mode === "password"
                ? qsTr("This step changes system settings (it turns a private-network service on or lets this console manage it). Type the administrator password; it is used for this step only and is not stored.")
                : qsTr("The network ID has 16 characters (0-9 and a-f). It is on the network's page at my.zerotier.com, or ask the friend who manages it. After joining, the network's administrator may need to approve this console.")
        }
        EntryForm {
            id: form
            focus: true
            width: Theme.px(1300)
            fields: page.mode === "password" ? [{label: qsTr("Administrator password"), secret: true}]
                                             : [{label: qsTr("Network ID"), placeholder: "8056c2e21c000001"}]
            lowercase: page.mode === "zerotier"
            allowSpace: page.mode !== "zerotier"
            charFilter: page.mode === "zerotier" ? /[0-9a-fA-F]/ : null
            okLabel: page.mode === "password" ? qsTr("Continue") : qsTr("Join")
            onSubmitted: (v) => {
                const text = (v[0] || "").trim()
                if (!text) { sounds.back(); return }
                if (page.mode === "zerotier" && !/^[0-9a-f]{16}$/.test(text.toLowerCase())) {
                    form.error = qsTr("A network ID has exactly 16 characters (0-9, a-f)")
                    sounds.back(); return
                }
                page.done = true
                if (page.mode === "password") remoteplay.retryWithPassword(text)
                else remoteplay.zerotierJoin(text.toLowerCase())
                win.back()
            }
            onCancelled: win.back()
        }
    }
}
