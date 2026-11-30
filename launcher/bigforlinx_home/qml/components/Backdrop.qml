// SPDX-License-Identifier: GPL-3.0-or-later
// Dynamic background: crossfades to new art whenever `key` changes. The new
// layer fades in while settling from a slight zoom (1.08 -> 1). A change in
// the middle of a transition restarts it from the current state: nothing
// queues, so holding a direction never builds up a backlog of fades.
// Art is the user's own cover when there is one, otherwise an original
// composition from the platform color and name (no third-party images).
import QtQuick
import QtQuick.Shapes
import ".."

Item {
    id: root
    property string key: ""
    property color tint: Theme.accent
    property string art: ""            // file URL of a cover, "" = generated
    property string label: ""          // big typographic watermark (platform)
    clip: true

    property int front: 0              // which layer is on top
    // key, tint, art and label change together, but in an undefined order:
    // swap once all of them have settled (several changes = one swap)
    onKeyChanged: Qt.callLater(swap)
    // Both layers are drawn once at start (layer B almost invisible for one
    // moment): the first crossfade then finds its scene graph nodes ready,
    // instead of building them mid-navigation (an 86 ms frame on the board).
    Component.onCompleted: {
        layerA.load(tint, art, label); layerA.opacity = 1
        layerB.load(tint, art, label); layerB.opacity = 0.01
        warm.start()
    }
    Timer { id: warm; interval: 250; onTriggered: if (root.front === 0 && !settle.running) layerB.opacity = 0 }

    function swap() {
        const next = front === 0 ? layerB : layerA
        const prev = front === 0 ? layerA : layerB
        next.load(tint, art, label)
        next.z = 2; prev.z = 1
        settle.stop()
        settle.target = next
        settle.start()
        front = 1 - front
    }

    ParallelAnimation {
        id: settle
        property Item target: null
        NumberAnimation { target: settle.target; property: "opacity"; from: 0; to: 1
                          duration: Theme.mBackdrop; easing.type: Easing.OutQuad }
        NumberAnimation { target: settle.target; property: "scale"; from: Theme.animations ? 1.08 : 1; to: 1
                          duration: Theme.mBackdrop * 1.6; easing.type: Theme.easeOut }
    }

    component Layer: Item {
        id: layer
        anchors.fill: parent
        opacity: 0
        property color c: Theme.accent
        property string src: ""
        property string text: ""
        function load(col, image, txt) { c = col; src = image; text = txt }

        // generated art: platform color fading into the theme background
        Rectangle {
            anchors.fill: parent
            visible: layer.src === ""
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Theme.bg }
                GradientStop { position: 0.55; color: Qt.darker(layer.c, 2.6) }
                GradientStop { position: 1; color: Qt.darker(layer.c, 1.5) }
            }
        }
        // soft light: two radial glows (cheap: a single fill each, no blur)
        Shape {
            anchors.fill: parent
            visible: layer.src === ""
            asynchronous: true
            ShapePath {
                strokeWidth: -1
                fillGradient: RadialGradient {
                    centerX: root.width * 0.78; centerY: root.height * 0.32
                    centerRadius: root.height * 0.75
                    focalX: centerX; focalY: centerY
                    GradientStop { position: 0; color: Qt.rgba(layer.c.r, layer.c.g, layer.c.b, 0.55) }
                    GradientStop { position: 1; color: "transparent" }
                }
                PathRectangle { width: root.width; height: root.height }
            }
            ShapePath {
                strokeWidth: -1
                fillGradient: RadialGradient {
                    centerX: root.width * 0.35; centerY: root.height * 1.05
                    centerRadius: root.height * 0.6
                    focalX: centerX; focalY: centerY
                    GradientStop { position: 0; color: Qt.rgba(Theme.accent2.r, Theme.accent2.g, Theme.accent2.b, 0.22) }
                    GradientStop { position: 1; color: "transparent" }
                }
                PathRectangle { width: root.width; height: root.height }
            }
        }
        Text {
            visible: layer.src === "" && layer.text !== ""
            anchors { right: parent.right; rightMargin: -root.width * 0.02; verticalCenter: parent.verticalCenter
                      verticalCenterOffset: -root.height * 0.12 }
            text: layer.text.toUpperCase()
            color: Qt.rgba(1, 1, 1, 0.06)
            font { family: Theme.font; pixelSize: root.height * 0.26; weight: Font.Black; letterSpacing: -root.height * 0.006 }
        }
        Image {
            anchors.fill: parent
            visible: layer.src !== ""
            source: layer.src
            fillMode: Image.PreserveAspectCrop
            sourceSize: Qt.size(root.width / 2, root.height / 2)   // a backdrop: half resolution is enough
            asynchronous: true
            cache: true
            smooth: true
        }
    }
    Layer { id: layerA }
    Layer { id: layerB }

    // legibility: dark from the left (details) and from the bottom (carousel)
    Rectangle {
        anchors.fill: parent; z: 3
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, 0.92) }
            GradientStop { position: 0.5; color: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, 0.35) }
            GradientStop { position: 1; color: "transparent" }
        }
    }
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: parent.height * 0.55; z: 3
        gradient: Gradient {
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 1; color: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, 0.95) }
        }
    }
}
