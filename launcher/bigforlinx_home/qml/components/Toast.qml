// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import ".."

Rectangle {
    id: toast
    property string kind: "info"
    anchors.horizontalCenter: parent.horizontalCenter
    y: shown ? Theme.px(150) : -height - Theme.px(20)
    property bool shown: false
    width: Math.min(msg.implicitWidth + Theme.px(80), parent.width - Theme.px(120))
    height: Theme.px(76)
    radius: height / 2
    color: Theme.surface2
    border.width: 2
    border.color: ({ok: Theme.ok, warn: Theme.warn, error: Theme.danger})[kind] || Theme.accent
    Behavior on y { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutBack } }

    function show(k, text) { kind = k; msg.text = text; shown = true; hide.restart() }
    Timer { id: hide; interval: 4000; onTriggered: toast.shown = false }
    Text {
        id: msg
        anchors.centerIn: parent
        color: Theme.text
        elide: Text.ElideRight
        width: Math.min(implicitWidth, toast.width - Theme.px(60))
        font { family: Theme.font; pixelSize: Theme.fontBody; weight: Font.DemiBold }
    }
}
