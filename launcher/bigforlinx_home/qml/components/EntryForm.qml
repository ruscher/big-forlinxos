// SPDX-License-Identifier: GPL-3.0-or-later
// Text fields + on-screen keyboard. OK on a field goes to the next one; on
// the last it submits. SELECT shows/hides secret fields.
import QtQuick
import ".."

FocusScope {
    id: form
    property var fields: []          // [{label, secret, placeholder, text}]
    property string error: ""
    property string status: ""       // progress shown in place of the error ("Connecting…")
    property string okLabel: qsTr("OK")
    property bool allowSpace: true
    property var charFilter: null
    property bool lowercase: false
    property int current: 0
    property bool reveal: false
    signal submitted(var values)
    signal cancelled()

    implicitWidth: Math.max(fieldCol.implicitWidth, kb.implicitWidth)
    implicitHeight: fieldCol.implicitHeight + Theme.px(22) + kb.implicitHeight

    function values() {
        const v = []
        for (let i = 0; i < rep.count; i++) v.push(rep.itemAt(i).text)
        return v
    }
    function clear() {
        for (let i = 0; i < rep.count; i++) rep.itemAt(i).text = ""
        current = 0
    }

    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_F1) { reveal = !reveal; e.accepted = true }
    }

    Column {
        id: fieldCol
        width: parent.width
        spacing: Theme.px(12)
        Repeater {
            id: rep
            model: form.fields
            TextEntry {
                required property var modelData
                required property int index
                width: Math.min(fieldCol.width, Theme.px(900))
                anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
                label: modelData.label
                secret: modelData.secret === true
                placeholder: modelData.placeholder || ""
                text: modelData.text || ""
                current: index === form.current
                reveal: form.reveal
                onTextChanged: { form.error = ""; form.status = "" }
                onClicked: { form.current = index; kb.forceActiveFocus() }
            }
        }
        Text {
            width: Math.min(fieldCol.width, Theme.px(900))
            anchors.horizontalCenter: parent.horizontalCenter
            visible: form.error !== "" || form.status !== ""
            text: form.error !== "" ? "⚠  " + form.error : "…  " + form.status
            color: form.error !== "" ? Theme.danger : Theme.textDim
            font.pixelSize: Theme.fontBody
            wrapMode: Text.WordWrap
        }
    }

    OnScreenKeyboard {
        id: kb
        focus: true
        anchors { top: fieldCol.bottom; topMargin: Theme.px(22); horizontalCenter: parent.horizontalCenter }
        target: rep.count > 0 ? rep.itemAt(form.current) : null
        allowSpace: form.allowSpace
        charFilter: form.charFilter
        lowercase: form.lowercase
        okLabel: form.current < rep.count - 1 ? qsTr("Next") : form.okLabel
        onAccepted: {
            if (form.current < rep.count - 1) form.current++
            else form.submitted(form.values())
        }
        onNextField: form.current = (form.current + 1) % rep.count
        onPreviousField: form.current = (form.current - 1 + rep.count) % rep.count
        onCancel: form.cancelled()
    }
}
