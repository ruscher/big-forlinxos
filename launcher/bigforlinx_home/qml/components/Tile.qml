// SPDX-License-Identifier: GPL-3.0-or-later
// Home card, expanding style: the selected card widens and shows its title
// and description; the others narrow to a strip with the icon. The art is
// the wallpaper's hexagons with the card's neon (qml/art); the icon sits in
// the centre hexagon like the logo on the wallpaper. Drawn by
// shaders/glass.frag: art over frosted glass, a light rim and, selected, a
// light running around the border. High contrast keeps plain black cards.
import QtQuick
import QtQuick.Effects
import ".."

FocusScope {
    id: tile
    property string icon: ""
    property string title: ""
    property string subtitle: ""
    property string art: ""            // qml/art/<id>.jpg
    property color tint: Theme.accent
    property color tint2: Theme.accent2
    property bool enabledLook: true
    property string badge: ""
    property bool expanded: false      // the wide card (set by the home page)
    property real wideWidth: width     // the text is laid out for the wide size
    signal activated()

    readonly property bool glass: Theme.name !== "contrast" && win.frost !== undefined
    property real focusAmount: activeFocus ? 1 : 0
    Behavior on focusAmount { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
    property real openAmount: expanded ? 1 : 0
    Behavior on openAmount { NumberAnimation { duration: Theme.slow; easing.type: Easing.OutCubic } }

    activeFocusOnTab: true
    z: activeFocus ? 2 : 1
    Keys.onReturnPressed: tile.activated()
    Keys.onEnterPressed: tile.activated()
    Keys.onSpacePressed: tile.activated()
    onActiveFocusChanged: if (activeFocus) sounds.move()

    // colored glow behind the selected card
    Rectangle {
        id: glowSrc
        anchors.fill: parent
        radius: Theme.radius
        color: tile.tint
        visible: false
    }
    Loader {
        anchors.fill: parent
        active: tile.activeFocus && Theme.name !== "contrast"
        sourceComponent: MultiEffect {
            source: glowSrc
            blurEnabled: true
            blur: 1.0
            blurMax: 48
            opacity: 0
            Component.onCompleted: opacity = 0.5
            Behavior on opacity { NumberAnimation { duration: Theme.normal } }
        }
    }

    // ---- card --------------------------------------------------------------------
    Image {
        id: artImage
        source: tile.art
        visible: false
        asynchronous: true
        cache: true
    }
    ShaderEffect {
        anchors.fill: parent
        visible: tile.glass
        blending: true
        property color tint: tile.tint
        property color tint2: tile.tint2
        property size size: Qt.size(width, height)
        property size viewport: Qt.size(win.width * Screen.devicePixelRatio, win.height * Screen.devicePixelRatio)
        // cover crop of the art at the card's current size
        readonly property real coverScale: artImage.implicitWidth > 0
            ? Math.max(width / artImage.implicitWidth, height / artImage.implicitHeight) : 1
        property size artScale: artImage.implicitWidth > 0
            ? Qt.size(width / (artImage.implicitWidth * coverScale), height / (artImage.implicitHeight * coverScale))
            : Qt.size(1, 1)
        property real radius: Theme.radius
        property real selected: tile.focusAmount
        property real time: 0
        // the art fades in; the narrow cards let more of the glass through
        property real artAlpha: artImage.status === Image.Ready ? 0.72 + 0.26 * tile.openAmount : 0
        property real flipY: GraphicsInfo.api === GraphicsInfo.OpenGL ? 1 : 0
        property real dim: tile.enabledLook ? 1 : 0.55
        property var frost: win.frost
        property var art: artImage
        fragmentShader: "../shaders/glass.frag.qsb"
        NumberAnimation on time {
            running: tile.activeFocus && Theme.animations && tile.glass
            from: 0; to: 3600; duration: 3600 * 1000
            loops: Animation.Infinite
        }
    }
    Rectangle {          // high contrast
        anchors.fill: parent
        visible: !tile.glass
        radius: Theme.radius
        color: "#000000"
        border.width: tile.activeFocus ? Theme.focusWidth : 1
        border.color: tile.activeFocus ? Theme.accent : Theme.border
    }

    // ---- content -------------------------------------------------------------------
    Item {
        id: content
        anchors.fill: parent
        clip: true
        opacity: tile.enabledLook ? 1 : 0.55

        // the icon in the centre hexagon, glowing in the card's color
        Item {
            id: iconBox
            readonly property real s: Theme.px(74) + Theme.px(46) * tile.openAmount
            width: s; height: s
            x: (parent.width - width) / 2
            y: parent.height * 0.44 - height / 2 - Theme.px(6) * tile.focusAmount
            Icon {
                anchors.fill: parent
                name: tile.icon
                size: Theme.px(120)
                color: Theme.name === "contrast" ? Theme.accent : "#ffffff"
                layer.enabled: tile.glass
                layer.effect: MultiEffect {
                    shadowEnabled: true
                    shadowColor: tile.tint
                    shadowBlur: 1.0
                    shadowOpacity: 0.55 + 0.45 * tile.focusAmount
                    shadowHorizontalOffset: 0
                    shadowVerticalOffset: 0
                    shadowScale: 1.04
                }
            }
        }
        Rectangle {
            visible: tile.badge !== ""
            anchors { right: parent.right; top: parent.top; margins: Theme.px(18) }
            height: Theme.px(36); width: badgeText.implicitWidth + Theme.px(22); radius: height / 2
            color: Qt.rgba(0, 0, 0, 0.45)
            border.color: Qt.rgba(1, 1, 1, 0.25)
            Text {
                id: badgeText
                anchors.centerIn: parent
                text: tile.badge
                color: "#ffffff"
                font { family: Theme.font; pixelSize: Theme.px(18); weight: Font.Bold }
            }
        }

        // narrow: the name, centered (smaller rather than cut: eight cards)
        Text {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Theme.px(10); bottomMargin: Theme.px(26) }
            opacity: 1 - tile.openAmount
            visible: opacity > 0.01
            horizontalAlignment: Text.AlignHCenter
            text: tile.title
            color: "#ffffff"
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: Theme.px(15)
            elide: Text.ElideRight
            font { family: Theme.font; pixelSize: Theme.fontBody; weight: Font.Bold }
        }
        // wide: title and description slide up (laid out for the wide size,
        // so nothing reflows while the card grows)
        Column {
            x: Theme.px(30)
            width: tile.wideWidth - 2 * Theme.px(30)
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Theme.px(26) - Theme.px(18) * (1 - tile.openAmount)
            opacity: Math.max(0, tile.openAmount * 1.6 - 0.6)
            visible: opacity > 0.01
            spacing: Theme.px(6)
            Text {
                width: parent.width
                text: tile.title
                color: "#ffffff"
                elide: Text.ElideRight
                style: Text.Raised
                styleColor: Qt.rgba(0, 0, 0, 0.4)
                font { family: Theme.font; pixelSize: Theme.fontLarge * 1.1; weight: Font.Bold }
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
            // a thin line in the card's color under the text
            Rectangle {
                width: Theme.px(56) * tile.openAmount; height: Theme.px(4); radius: height / 2
                color: tile.tint
            }
        }
    }
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        // the mouse selects what it points at, like the controller - only when
        // it really moves: cards resizing under a still pointer must not
        // steal the focus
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
