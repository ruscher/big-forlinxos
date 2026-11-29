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
            Row {
                spacing: Theme.px(12)
                Rectangle {
                    width: Theme.px(40); height: width; radius: width / 2
                    anchors.verticalCenter: parent.verticalCenter
                    color: ({"A": "#34d399", "B": "#fb7185", "X": "#60a5fa", "Y": "#fbbf24"})[modelData.btn] || Theme.surface2
                    border.color: Theme.border
                    Text {
                        anchors.centerIn: parent
                        text: modelData.btn === "MENU" ? "≡" : (modelData.btn === "LB/RB" ? "⇆" : modelData.btn)
                        color: "#0b1020"
                        font { family: Theme.font; pixelSize: Theme.px(20); weight: Font.Black }
                    }
                }
                Text {
                    text: modelData.text
                    color: Theme.textDim
                    font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.Medium }
                    anchors.verticalCenter: parent.verticalCenter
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
