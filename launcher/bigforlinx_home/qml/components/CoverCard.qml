// SPDX-License-Identifier: GPL-3.0-or-later
// A game in the carousel: the user's cover image when there is one, or a
// generated cover in Big ForlinxOS' own style. `selected` (the carousel's
// current item) grows the card and lights its edge; nothing here takes the
// keyboard focus - the page drives the carousel.
import QtQuick
import ".."

Item {
    id: card
    property var game: ({})
    property bool selected: false
    property bool lit: false                     // the carousel row has the focus
    width: Theme.px(250)
    height: Theme.px(250)
    z: selected ? 2 : 1

    readonly property color tint: game.color && game.color !== "#1f1f1f" ? game.color : "#4b5563"
    readonly property string initials: {
        const words = (game.title || "").replace(/[^\p{L}\p{N} ]/gu, " ").split(" ").filter(w => w.length > 0)
        return words.slice(0, 2).map(w => w[0]).join("").toUpperCase()
    }

    Item {
        id: face
        anchors.centerIn: parent
        width: parent.width
        height: parent.height
        scale: card.selected ? 1.0 : 0.78
        opacity: card.selected || !card.lit ? 1 : 0.72
        Behavior on scale { NumberAnimation { duration: Theme.mCard; easing.type: Theme.easeOut } }
        Behavior on opacity { NumberAnimation { duration: Theme.mCard } }

        // glow under the selected card: the card's own color, offset down
        Rectangle {
            anchors { fill: parent; topMargin: Theme.px(26); leftMargin: Theme.px(18); rightMargin: Theme.px(18)
                      bottomMargin: -Theme.px(14) }
            radius: Theme.radius
            color: card.tint
            opacity: card.selected && card.lit ? 0.45 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.mCard } }
        }

        Rectangle {
            id: plate
            anchors.fill: parent
            radius: Theme.radius
            clip: true
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.lighter(card.tint, 1.35) }
                GradientStop { position: 1; color: Qt.darker(card.tint, 2.4) }
            }
            // generated cover (a Linux game: its own icon on it)
            Image {
                id: appIcon
                visible: !cover.visible && status === Image.Ready
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: Theme.px(46) }
                width: Theme.px(104); height: width
                source: card.game.icon || ""
                sourceSize: Qt.size(width * 2, height * 2)
                fillMode: Image.PreserveAspectFit
                asynchronous: true
            }
            Text {
                visible: !cover.visible && !appIcon.visible
                anchors { right: parent.right; bottom: parent.bottom; rightMargin: -Theme.px(10); bottomMargin: -Theme.px(30) }
                text: card.initials
                color: Qt.rgba(1, 1, 1, 0.13)
                font { family: Theme.font; pixelSize: card.height * 0.62; weight: Font.Black }
            }
            Text {
                visible: !cover.visible
                anchors { left: parent.left; top: parent.top; margins: Theme.px(18) }
                text: (card.game.maker || card.game.platformName || "").toUpperCase()
                color: Qt.rgba(1, 1, 1, 0.75)
                font { family: Theme.font; pixelSize: Theme.px(15); weight: Font.Bold; letterSpacing: Theme.px(2) }
            }
            Text {
                visible: !cover.visible
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Theme.px(18) }
                text: card.game.title || ""
                color: "#ffffff"
                wrapMode: Text.WordWrap
                maximumLineCount: 3
                elide: Text.ElideRight
                font { family: Theme.font; pixelSize: Theme.px(25); weight: Font.Bold }
            }
            Image {
                id: cover
                anchors.fill: parent
                source: card.game.art || ""
                visible: status === Image.Ready
                fillMode: Image.PreserveAspectCrop
                sourceSize: Qt.size(Theme.px(250) * 1.25, Theme.px(250) * 1.25)
                asynchronous: true
                cache: true
            }
        }
        // focus edge: white when the carousel has the focus, soft otherwise
        Rectangle {
            anchors.fill: parent
            anchors.margins: -Theme.px(5)
            radius: Theme.radius + Theme.px(5)
            color: "transparent"
            border.width: Theme.focusWidth
            border.color: "#ffffff"
            opacity: card.selected && card.lit ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.mFocus } }
        }
        Icon {
            visible: card.game.favorite === true
            name: "star-filled"; size: Theme.px(30); color: "#fbbf24"
            anchors { right: parent.right; top: parent.top; margins: Theme.px(12) }
        }
    }
}
