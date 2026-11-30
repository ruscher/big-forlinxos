// SPDX-License-Identifier: GPL-3.0-or-later
// Large focusable card used on the home screen: frosted glass over the
// wallpaper with the card's abstract art (shaders/glass.frag). Focused, it
// grows, a light runs around its border and a reflection sweeps across it.
// High contrast keeps the plain black card with a solid border.
import QtQuick
import QtQuick.Effects
import ".."

FocusScope {
    id: tile
    property string icon: ""
    property string title: ""
    property string subtitle: ""
    property string art: ""            // abstract image (qml/art/<id>.jpg)
    property color tint: Theme.accent
    property color tint2: Theme.accent2
    property bool enabledLook: true
    property string badge: ""
    signal activated()

    readonly property bool glass: Theme.name !== "contrast" && win.frost !== undefined
    // 0..1: how focused the card looks (drives the shader's border light)
    property real focusAmount: activeFocus ? 1 : 0
    Behavior on focusAmount { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }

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
        anchors.fill: parent
        radius: Theme.radius
        color: tile.tint
        visible: false
    }
    // Only the focused card owns a glow: a blur keeps several GPU layers
    // alive even at opacity 0, so it is created on focus and dropped after.
    Loader {
        anchors.fill: parent
        active: tile.activeFocus && Theme.name !== "contrast"
        sourceComponent: MultiEffect {
            source: glowSrc
            blurEnabled: true
            blur: 1.0
            blurMax: 48
            opacity: 0
            Component.onCompleted: opacity = 0.6
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        }
    }

    // ---- glass ---------------------------------------------------------------
    Image {
        id: artImage
        source: tile.art
        visible: false
        asynchronous: true
        cache: true
        sourceSize: Qt.size(Math.round(tile.width * 1.1), Math.round(tile.height * 1.1))
    }
    ShaderEffect {
        id: glassFx
        anchors.fill: parent
        visible: tile.glass
        blending: true
        property color tint: tile.tint
        property color tint2: tile.tint2
        property size size: Qt.size(width, height)
        property size viewport: Qt.size(win.width * Screen.devicePixelRatio, win.height * Screen.devicePixelRatio)
        property real radius: Theme.radius
        property real selected: tile.focusAmount
        property real time: 0
        property real artAlpha: artImage.status === Image.Ready ? (Theme.name === "light" ? 0.62 : 0.50) : 0
        Behavior on artAlpha { NumberAnimation { duration: Theme.slow } }
        // gl_FragCoord starts at the bottom with OpenGL, at the top elsewhere
        property real flipY: GraphicsInfo.api === GraphicsInfo.OpenGL ? 1 : 0
        property real dim: tile.enabledLook ? 1 : 0.55
        property var frost: win.frost
        property var art: artImage
        fragmentShader: "../shaders/glass.frag.qsb"

        // the border light runs only on the focused card (nothing animates
        // on the others: no redraws while the home screen sits still)
        NumberAnimation on time {
            running: tile.activeFocus && Theme.animations && tile.glass
            from: 0; to: 3600; duration: 3600 * 1000
            loops: Animation.Infinite
        }
    }

    // ---- plain card (high contrast) -----------------------------------------
    Rectangle {
        anchors.fill: parent
        visible: !tile.glass
        radius: Theme.radius
        color: "#000000"
        border.width: tile.activeFocus ? Theme.focusWidth : 1
        border.color: tile.activeFocus ? Theme.accent : Theme.border
        opacity: tile.enabledLook ? 1 : 0.55
    }

    // ---- content -------------------------------------------------------------
    Item {
        anchors.fill: parent
        opacity: tile.enabledLook ? 1 : 0.55

        Icon {
            id: iconItem
            name: tile.icon
            size: Theme.px(96)
            anchors { left: parent.left; top: parent.top; margins: Theme.px(32) }
            color: Theme.name === "contrast" ? Theme.accent : "#ffffff"
            // floats up a little while selected
            transform: Translate { y: -Theme.px(6) * tile.focusAmount }
            layer.enabled: tile.glass
            layer.effect: MultiEffect {
                shadowEnabled: true
                shadowColor: Qt.rgba(0, 0, 0, 0.55)
                shadowBlur: 0.6
                shadowVerticalOffset: Theme.px(3)
            }
        }
        Rectangle {
            visible: tile.badge !== ""
            anchors { right: parent.right; top: parent.top; margins: Theme.px(26) }
            height: Theme.px(40); width: badgeText.implicitWidth + Theme.px(24); radius: height / 2
            color: Qt.rgba(0, 0, 0, 0.35)
            border.color: Qt.rgba(1, 1, 1, 0.25)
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
                style: tile.glass ? Text.Raised : Text.Normal
                styleColor: Qt.rgba(0, 0, 0, 0.35)
                font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
            }
            Text {
                width: parent.width
                text: tile.subtitle
                color: Qt.rgba(1, 1, 1, 0.85)
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
                font { family: Theme.font; pixelSize: Theme.fontSmall }
            }
        }
    }
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        // the mouse selects what it points at, like the controller - only when
        // it really moves: cards sliding under a still pointer (the entry
        // animation) must not steal the focus
        onPositionChanged: (mouse) => {
            const g = mapToGlobal(mouse.x, mouse.y)
            const last = win.lastPointer
            win.lastPointer = g
            if (last && (Math.abs(g.x - last.x) > 2 || Math.abs(g.y - last.y) > 2))
                tile.forceActiveFocus()
        }
        onClicked: { tile.forceActiveFocus(); tile.activated() }
    }
}
