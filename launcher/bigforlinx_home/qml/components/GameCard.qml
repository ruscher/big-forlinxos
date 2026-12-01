// SPDX-License-Identifier: GPL-3.0-or-later
// Game entry: the game's cover (its own or downloaded, covers.py) under the
// title; without a cover, a card generated from the platform color.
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
        clip: true
        Image {
            id: cover
            anchors.fill: parent
            anchors.margins: parent.border.width
            source: card.game.art || ""
            visible: status === Image.Ready
            fillMode: Image.PreserveAspectCrop
            verticalAlignment: Image.AlignTop
            sourceSize.width: Math.round(card.width * 1.25)
            asynchronous: true
            cache: true
        }
        // the title stays readable over any cover
        Rectangle {
            anchors.fill: cover
            visible: cover.visible
            gradient: Gradient {
                GradientStop { position: 0.0; color: Qt.rgba(0, 0, 0, 0.45) }
                GradientStop { position: 0.35; color: "transparent" }
                GradientStop { position: 0.55; color: Qt.rgba(0, 0, 0, 0.25) }
                GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.88) }
            }
        }
        Text {
            anchors { left: parent.left; top: parent.top; margins: Theme.px(16) }
            text: (card.game.platformName || "").toUpperCase()
            color: Qt.rgba(1, 1, 1, 0.7)
            font { family: Theme.font; pixelSize: Theme.px(15); weight: Font.Bold; letterSpacing: Theme.px(1) }
        }
        Image {             // a Linux game: its own icon
            visible: !cover.visible && status === Image.Ready
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: Theme.px(28) }
            width: Theme.px(72); height: width
            source: card.game.icon || ""
            sourceSize: Qt.size(width * 2, height * 2)
            fillMode: Image.PreserveAspectFit
            asynchronous: true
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
