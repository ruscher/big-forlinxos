// SPDX-License-Identifier: GPL-3.0-or-later
// Focusable row used in lists and settings.
import QtQuick
import QtQuick.Layouts
import ".."

FocusScope {
    id: row
    property string icon: ""
    property string title: ""
    property string subtitle: ""
    property string value: ""
    property color valueColor: Theme.accent
    property bool chevron: false
    signal activated()
    signal stepLeft()
    signal stepRight()
    implicitHeight: Theme.px(subtitle !== "" ? 104 : 84)
    Keys.onReturnPressed: row.activated()
    Keys.onEnterPressed: row.activated()
    Keys.onLeftPressed: (e) => { row.stepLeft(); e.accepted = false }
    Keys.onRightPressed: (e) => { row.stepRight(); e.accepted = false }
    onActiveFocusChanged: if (activeFocus) sounds.move()

    Rectangle {
        anchors.fill: parent
        radius: Theme.radiusSmall
        color: row.activeFocus ? Theme.surface2 : Qt.rgba(Theme.surface.r, Theme.surface.g, Theme.surface.b, Theme.cardOpacity)
        border.width: row.activeFocus ? Theme.focusWidth : 1
        border.color: row.activeFocus ? Theme.accent : Theme.border
        Behavior on color { ColorAnimation { duration: Theme.fast } }
    }
    RowLayout {
        anchors { fill: parent; leftMargin: Theme.px(28); rightMargin: Theme.px(28) }
        spacing: Theme.px(20)
        Icon { visible: row.icon !== ""; name: row.icon; size: Theme.px(36); color: row.activeFocus ? Theme.accent : Theme.text }
        Column {
            Layout.fillWidth: true
            spacing: Theme.px(4)
            Text {
                width: parent.width
                text: row.title
                color: Theme.text
                elide: Text.ElideRight
                font { family: Theme.font; pixelSize: Theme.fontBody; weight: Font.DemiBold }
            }
            Text {
                visible: row.subtitle !== ""
                width: parent.width
                text: row.subtitle
                color: Theme.textDim
                elide: Text.ElideRight
                font { family: Theme.font; pixelSize: Theme.fontSmall }
            }
        }
        Text {
            visible: row.value !== ""
            text: row.value
            color: row.valueColor
            font { family: Theme.font; pixelSize: Theme.fontBody; weight: Font.Bold }
        }
        Icon { visible: row.chevron; name: "chevron"; size: Theme.px(28); color: Theme.textDim }
    }
    MouseArea { anchors.fill: parent; onClicked: { row.forceActiveFocus(); row.activated() } }
}
