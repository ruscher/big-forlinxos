// SPDX-License-Identifier: GPL-3.0-or-later
// Large focusable card used on the home screen.
import QtQuick
import QtQuick.Effects
import ".."

FocusScope {
    id: tile
    property string icon: ""
    property string title: ""
    property string subtitle: ""
    property color tint: Theme.accent
    property color tint2: Theme.accent2
    property bool enabledLook: true
    property string badge: ""
    signal activated()

    width: Theme.px(300)
    height: Theme.px(360)
    activeFocusOnTab: true
    scale: activeFocus ? 1.07 : 1.0
    z: activeFocus ? 2 : 1
    Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }

    Keys.onReturnPressed: tile.activated()
    Keys.onEnterPressed: tile.activated()
    Keys.onSpacePressed: tile.activated()
    onActiveFocusChanged: if (activeFocus) sounds.move()

    // glow behind the focused card
    Rectangle {
        id: glowSrc
        anchors.fill: card
        radius: card.radius
        color: tile.tint
        visible: false
    }
    // Only the focused card owns a glow: a blur keeps several GPU layers
    // alive even at opacity 0, so it is created on focus and dropped after.
    Loader {
        anchors.fill: card
        active: tile.activeFocus && Theme.name !== "contrast"
        sourceComponent: MultiEffect {
            source: glowSrc
            blurEnabled: true
            blur: 1.0
            blurMax: 48
            opacity: 0
            Component.onCompleted: opacity = 0.55
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        }
    }

    Rectangle {
        id: card
        anchors.fill: parent
        radius: Theme.radius
        clip: true
        color: Theme.surface
        border.width: tile.activeFocus ? Theme.focusWidth : 1
        border.color: tile.activeFocus ? (Theme.name === "contrast" ? Theme.accent : "#ffffff") : Theme.border
        opacity: tile.enabledLook ? 1 : 0.55

        gradient: Gradient {
            orientation: Gradient.Vertical
            GradientStop { position: 0.0; color: Theme.name === "contrast" ? "#000" : Qt.darker(tile.tint, Theme.name === "light" ? 1.0 : 1.25) }
            GradientStop { position: 1.0; color: Theme.name === "contrast" ? "#000" : Qt.darker(tile.tint2, Theme.name === "light" ? 1.1 : 1.9) }
        }
        // soft highlight
        Rectangle {
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: parent.height * 0.5
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.rgba(1, 1, 1, Theme.name === "contrast" ? 0 : 0.18) }
                GradientStop { position: 1; color: "transparent" }
            }
        }
        Icon {
            name: tile.icon
            size: Theme.px(96)
            anchors { left: parent.left; top: parent.top; margins: Theme.px(32) }
            color: Theme.name === "contrast" ? Theme.accent : "#ffffff"
        }
        Rectangle {
            visible: tile.badge !== ""
            anchors { right: parent.right; top: parent.top; margins: Theme.px(26) }
            height: Theme.px(40); width: badgeText.implicitWidth + Theme.px(24); radius: height / 2
            color: Qt.rgba(0, 0, 0, 0.35)
            Text {
                id: badgeText
                anchors.centerIn: parent
                text: tile.badge
                color: "#ffffff"
                font { family: Theme.font; pixelSize: Theme.px(20); weight: Font.Bold }
            }
        }
        Column {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Theme.px(30) }
            spacing: Theme.px(6)
            Text {
                width: parent.width
                text: tile.title
                color: "#ffffff"
                wrapMode: Text.WordWrap
                font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
            }
            Text {
                width: parent.width
                text: tile.subtitle
                color: Qt.rgba(1, 1, 1, 0.82)
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
                font { family: Theme.font; pixelSize: Theme.fontSmall }
            }
        }
    }
    MouseArea {
        anchors.fill: parent
        onClicked: { tile.forceActiveFocus(); tile.activated() }
    }
}
