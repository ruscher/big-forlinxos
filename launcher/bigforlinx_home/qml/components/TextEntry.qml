// SPDX-License-Identifier: GPL-3.0-or-later
// A labelled text field edited through OnScreenKeyboard (or a real keyboard).
import QtQuick
import ".."

Item {
    id: entry
    property string label: ""
    property string text: ""
    property string placeholder: ""
    property bool secret: false
    property bool reveal: false
    property bool current: false
    signal clicked()

    implicitWidth: Theme.px(760)
    implicitHeight: col.implicitHeight

    Column {
        id: col
        width: parent.width
        spacing: Theme.px(8)
        Text {
            text: entry.label
            color: entry.current ? Theme.text : Theme.textDim
            font.pixelSize: Theme.fontSmall
            font.bold: true
        }
        Rectangle {
            width: parent.width
            height: Theme.px(66)
            radius: Theme.radiusSmall
            color: Theme.surface
            border.width: entry.current ? Theme.focusWidth : 1
            border.color: entry.current ? Theme.accent : Theme.border
            Text {
                id: value
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: Theme.px(22) }
                text: entry.text.length === 0 ? entry.placeholder
                      : (entry.secret && !entry.reveal ? "●".repeat(entry.text.length) : entry.text)
                color: entry.text.length === 0 ? Theme.textDim : Theme.text
                font.pixelSize: Theme.fontLarge
                font.family: entry.secret && !entry.reveal ? Theme.font : Theme.monoFont
                elide: Text.ElideLeft
            }
            // caret
            Rectangle {
                visible: entry.current
                width: Theme.px(3)
                height: Theme.px(40)
                color: Theme.accent
                anchors.verticalCenter: parent.verticalCenter
                x: Math.min(parent.width - Theme.px(24),
                            Theme.px(22) + (entry.text.length ? value.contentWidth + Theme.px(4) : 0))
                SequentialAnimation on opacity {
                    running: entry.current && Theme.animations
                    loops: Animation.Infinite
                    NumberAnimation { to: 0; duration: 500 }
                    NumberAnimation { to: 1; duration: 500 }
                }
            }
            MouseArea { anchors.fill: parent; onClicked: entry.clicked() }
        }
    }
}
