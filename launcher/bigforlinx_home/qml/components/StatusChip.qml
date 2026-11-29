// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import ".."

Rectangle {
    id: chip
    property string icon: ""
    property string label: ""
    property bool warn: false
    implicitHeight: Theme.px(48)
    implicitWidth: row.implicitWidth + Theme.px(28)
    radius: height / 2
    color: Qt.rgba(Theme.surface.r, Theme.surface.g, Theme.surface.b, Theme.cardOpacity)
    border.color: warn ? Theme.warn : Theme.border
    border.width: 1
    Row {
        id: row
        anchors.centerIn: parent
        spacing: Theme.px(8)
        Icon { name: chip.icon; size: Theme.px(26); color: chip.warn ? Theme.warn : Theme.text; anchors.verticalCenter: parent.verticalCenter }
        Text {
            visible: chip.label !== ""
            text: chip.label
            color: chip.warn ? Theme.warn : Theme.text
            font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.DemiBold }
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
