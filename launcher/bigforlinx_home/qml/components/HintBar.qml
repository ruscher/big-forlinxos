// SPDX-License-Identifier: GPL-3.0-or-later
// Bottom bar telling which controller button does what on the current screen.
import QtQuick
import ".."

Item {
    id: bar
    property var hints: []      // [{btn: "A", text: "Select"}, ...]
    height: Theme.px(84)

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 1; color: Qt.rgba(0, 0, 0, Theme.name === "light" ? 0.06 : 0.35) }
        }
    }
    Row {
        anchors { right: parent.right; rightMargin: Theme.margin; verticalCenter: parent.verticalCenter }
        spacing: Theme.px(36)
        Repeater {
            model: bar.hints
            Item {
                id: hint
                required property var modelData
                width: row.implicitWidth; height: Theme.px(64)
                Row {
                    id: row
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Theme.px(12)
                    Rectangle {
                        width: Theme.px(40); height: width; radius: width / 2
                        anchors.verticalCenter: parent.verticalCenter
                        color: ({"A": "#34d399", "B": "#fb7185", "X": "#60a5fa", "Y": "#fbbf24"})[hint.modelData.btn] || Theme.surface2
                        border.color: area.containsMouse ? Theme.accent : Theme.border
                        border.width: area.containsMouse ? Theme.px(3) : 1
                        Text {
                            anchors.centerIn: parent
                            text: ({"MENU": "≡", "LB/RB": "⇆", "SELECT": "⧉"})[hint.modelData.btn] || hint.modelData.btn
                            color: "#0b1020"
                            font { family: Theme.font; pixelSize: Theme.px(20); weight: Font.Black }
                        }
                    }
                    Text {
                        text: hint.modelData.text
                        color: area.containsMouse ? Theme.text : Theme.textDim
                        font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.Medium }
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
                // a click does what the controller button does (the focused item gets
                // the same key); split buttons use the half that was clicked
                MouseArea {
                    id: area
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: (m) => {
                        const first = m.x < width / 2
                        const keys = {"A": Qt.Key_Return, "B": Qt.Key_Escape, "X": Qt.Key_F3, "Y": Qt.Key_F2,
                                      "MENU": Qt.Key_Menu, "SELECT": Qt.Key_F1, "LB/RB": first ? Qt.Key_PageUp : Qt.Key_PageDown,
                                      "◀▶": first ? Qt.Key_Left : Qt.Key_Right, "▲▼": first ? Qt.Key_Up : Qt.Key_Down}
                        const k = keys[hint.modelData.btn]
                        if (k !== undefined && typeof controllerKeys !== "undefined") controllerKeys.press(k)
                    }
                }
            }
        }
    }
    Text {
        anchors { left: parent.left; leftMargin: Theme.margin; verticalCenter: parent.verticalCenter }
        text: "Big ForlinxOS " + home.version
        color: Theme.textDim
        opacity: 0.6
        font { family: Theme.font; pixelSize: Theme.px(17) }
    }
}
