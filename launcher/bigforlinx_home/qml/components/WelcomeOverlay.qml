// SPDX-License-Identifier: GPL-3.0-or-later
// Welcome screen shown when the launcher starts: the logo animates in while
// the library loads, then "press a button" waits for any controller button,
// key or click. Nothing waits artificially: a button press at any moment
// (even during the logo animation) goes straight to the home screen.
// The connected controllers are listed live (gamepads.names).
import QtQuick
import QtQuick.Shapes
import ".."

FocusScope {
    id: root
    signal dismissed()
    property bool shown: false
    visible: opacity > 0
    opacity: shown ? 1 : 0
    enabled: shown
    Behavior on opacity { NumberAnimation { duration: Theme.mPage * 1.6; easing.type: Easing.InOutQuad } }

    function show() { shown = true; forceActiveFocus(); intro.restart() }
    function dismiss() {
        if (!shown) return
        shown = false
        intro.stop()
        sounds.select()
        dismissed()
    }
    Keys.onPressed: (e) => { dismiss(); e.accepted = true }
    MouseArea { anchors.fill: parent; onClicked: root.dismiss() }

    Rectangle { anchors.fill: parent; color: Theme.bg }
    Image {
        id: wall
        anchors.fill: parent
        source: "../wallpaper.jpg"
        sourceSize: Qt.size(root.width, root.height)
        fillMode: Image.PreserveAspectCrop
        opacity: 0.85
        asynchronous: true
    }
    // The wallpaper has the brand's medallion (a hexagon) above its centre:
    // the animated logo lights up exactly inside it. Fractions of the 16:9
    // image (branding/wallpaper.jpg), kept right on any screen shape.
    readonly property real wallH: Math.max(height, width * 9 / 16)
    readonly property real medallionY: height / 2 + (0.424 - 0.5) * wallH
    readonly property real markSize: wallH * 0.23
    // zoom out slightly as the welcome screen leaves (the home "arrives")
    scale: shown ? 1 : 1.06
    Behavior on scale { NumberAnimation { duration: Theme.mPage * 1.6; easing.type: Theme.easeOut } }

    Column {
        anchors.horizontalCenter: parent.horizontalCenter
        y: root.medallionY - root.markSize / 2
        spacing: Theme.px(30)

        Item {
            anchors.horizontalCenter: parent.horizontalCenter
            width: root.markSize; height: width
            // halo behind the mark
            Shape {
                id: halo
                anchors.centerIn: parent
                width: parent.width * 2.4; height: width
                opacity: 0
                ShapePath {
                    strokeWidth: -1
                    fillGradient: RadialGradient {
                        centerX: halo.width / 2; centerY: halo.height / 2; centerRadius: halo.width / 2
                        focalX: centerX; focalY: centerY
                        GradientStop { position: 0; color: Theme.accent }
                        GradientStop { position: 1; color: "transparent" }
                    }
                    PathRectangle { width: halo.width; height: halo.height }
                }
            }
            Image {
                id: mark
                anchors.fill: parent
                source: "../icons/logo.png"
                sourceSize: Qt.size(width * 2, height * 2)
                opacity: 0
                scale: 0.82
            }
        }
        Item {
            anchors.horizontalCenter: parent.horizontalCenter
            width: word.implicitWidth; height: word.implicitHeight
            clip: true
            Text {
                id: word
                text: "BIG FORLINX"
                color: Theme.text
                opacity: 0
                font { family: Theme.font; pixelSize: Theme.px(84); weight: Font.Black; letterSpacing: Theme.px(14) }
            }
            // light sweep across the name
            Rectangle {
                id: sweep
                width: Theme.px(140); height: parent.height * 1.6
                y: -parent.height * 0.3
                x: -width
                rotation: 18
                opacity: 0.7
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "transparent" }
                    GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.55) }
                    GradientStop { position: 1; color: "transparent" }
                }
            }
        }
        Text {
            id: tagline
            anchors.horizontalCenter: parent.horizontalCenter
            text: qsTr("Welcome to Big ForlinxOS")
            color: Theme.textDim
            opacity: 0
            font { family: Theme.font; pixelSize: Theme.fontLarge }
        }
    }

    Column {
        id: prompt
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.px(120) }
        spacing: Theme.px(18)
        opacity: 0
        Text {
            id: press
            anchors.horizontalCenter: parent.horizontalCenter
            text: gamepads.names.length > 0 ? qsTr("Press a button on your controller to start")
                                            : qsTr("Press any key to start")
            color: Theme.text
            font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
            SequentialAnimation on opacity {
                running: root.shown && prompt.opacity > 0.9
                loops: Animation.Infinite
                NumberAnimation { to: 0.45; duration: 1100; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 1100; easing.type: Easing.InOutSine }
            }
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.px(14)
            Icon { name: "pad"; size: Theme.px(32); color: gamepads.names.length > 0 ? Theme.ok : Theme.textDim
                   anchors.verticalCenter: parent.verticalCenter }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: gamepads.names.length > 0 ? gamepads.names.join("  ·  ")
                                                : qsTr("No controller connected: plug one in (USB) or use the keyboard")
                color: Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontSmall }
            }
        }
    }

    SequentialAnimation {
        id: intro
        PropertyAction { targets: [mark, word, tagline, prompt, halo]; property: "opacity"; value: 0 }
        PropertyAction { target: mark; property: "scale"; value: Theme.animations ? 0.82 : 1 }
        PropertyAction { target: sweep; property: "x"; value: -sweep.width }
        ParallelAnimation {
            NumberAnimation { target: mark; property: "opacity"; to: 1; duration: Theme.slow; easing.type: Easing.OutQuad }
            NumberAnimation { target: mark; property: "scale"; to: 1; duration: Theme.slow * 1.6; easing.type: Theme.easeEmph }
            SequentialAnimation {
                NumberAnimation { target: halo; property: "opacity"; to: 0.5; duration: Theme.slow }
                NumberAnimation { target: halo; property: "opacity"; to: 0.28; duration: Theme.slow * 2 }
            }
            SequentialAnimation {
                PauseAnimation { duration: Theme.slow * 0.6 }
                NumberAnimation { target: word; property: "opacity"; to: 1; duration: Theme.slow }
            }
            SequentialAnimation {
                PauseAnimation { duration: Theme.slow * 1.1 }
                NumberAnimation { target: sweep; property: "x"; to: word.width + sweep.width; duration: Theme.slow * 1.8
                                  easing.type: Easing.InOutQuad }
            }
            SequentialAnimation {
                PauseAnimation { duration: Theme.slow * 1.4 }
                NumberAnimation { target: tagline; property: "opacity"; to: 1; duration: Theme.slow }
            }
        }
        NumberAnimation { target: prompt; property: "opacity"; to: 1; duration: Theme.normal }
    }
}
