// SPDX-License-Identifier: GPL-3.0-or-later
// Game entry: platform-colored card with the title (no cover art is shipped;
// the card is generated so the library looks good without scraping).
import QtQuick
import ".."

FocusScope {
    id: card
    property var game: ({})
    signal activated()
    signal favorite()
    width: Theme.px(260)
    height: Theme.px(190)
    scale: activeFocus ? 1.08 : 1
    z: activeFocus ? 2 : 1
    Behavior on scale { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
    Keys.onReturnPressed: card.activated()
    Keys.onEnterPressed: card.activated()
    Keys.onPressed: (e) => { if (e.key === Qt.Key_F2) { card.favorite(); e.accepted = true } }
    onActiveFocusChanged: if (activeFocus) sounds.move()

    Rectangle {
        anchors.fill: parent
        radius: Theme.radiusSmall
        border.width: card.activeFocus ? Theme.focusWidth : 1
        border.color: card.activeFocus ? "#ffffff" : Qt.rgba(1, 1, 1, 0.12)
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.lighter(card.game.color || "#334", 1.25) }
            GradientStop { position: 1; color: Qt.darker(card.game.color || "#334", 2.2) }
        }
        Text {
            anchors { left: parent.left; top: parent.top; margins: Theme.px(16) }
            text: (card.game.platformName || "").toUpperCase()
            color: Qt.rgba(1, 1, 1, 0.7)
            font { family: Theme.font; pixelSize: Theme.px(15); weight: Font.Bold; letterSpacing: Theme.px(1) }
        }
        Icon {
            visible: card.game.favorite === true
            name: "star-filled"; size: Theme.px(28); color: "#fbbf24"
            anchors { right: parent.right; top: parent.top; margins: Theme.px(12) }
        }
        Text {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Theme.px(16) }
            text: card.game.title || ""
            color: "#ffffff"
            wrapMode: Text.WordWrap
            maximumLineCount: 3
            elide: Text.ElideRight
            font { family: Theme.font; pixelSize: Theme.px(22); weight: Font.Bold }
        }
    }
    MouseArea { anchors.fill: parent; onClicked: { card.forceActiveFocus(); card.activated() } }
}
