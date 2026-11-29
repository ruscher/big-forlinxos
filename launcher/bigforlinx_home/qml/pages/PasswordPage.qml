// SPDX-License-Identifier: GPL-3.0-or-later
// Settings > Administrator password: change it with the current one.
import QtQuick
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("Administrator password")
    readonly property bool textEntry: true      // Main.qml: B erases instead of going back
    property var hints: [{btn: "A", text: qsTr("Type")}, {btn: "B", text: qsTr("Erase / back")},
                         {btn: "Y", text: qsTr("Shift")}, {btn: "LB/RB", text: qsTr("Field")}, {btn: "MENU", text: qsTr("OK")}]
    focus: true
    Component.onCompleted: form.forceActiveFocus()

    Column {
        anchors { top: parent.top; topMargin: Theme.px(10); horizontalCenter: parent.horizontalCenter }
        spacing: Theme.px(22)
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            width: Theme.px(1100)
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: qsTr("At least %1 characters. It is asked to install software and updates and to change system settings.").arg(firstRun.minLength)
            color: Theme.textDim; font.pixelSize: Theme.fontBody
        }
        EntryForm {
            id: form
            focus: true
            width: Theme.px(1300)
            fields: [{label: qsTr("Current password"), secret: true},
                     {label: qsTr("New password"), secret: true},
                     {label: qsTr("Confirm the new password"), secret: true}]
            okLabel: qsTr("Change")
            onSubmitted: (v) => {
                const err = firstRun.changePassword(v[0], v[1], v[2])
                if (err) { form.error = err; sounds.back(); return }
                toast.show("ok", qsTr("Password changed."))
                win.back()
            }
            onCancelled: win.back()
        }
    }
}
