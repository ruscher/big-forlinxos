// SPDX-License-Identifier: GPL-3.0-or-later
// White line icon from ../icons, optionally tinted.
import QtQuick
import QtQuick.Effects

Item {
    id: root
    property string name: ""
    property color color: "#ffffff"
    property int size: 48
    implicitWidth: size
    implicitHeight: size

    Image {
        id: img
        anchors.fill: parent
        source: root.name ? "../icons/" + root.name + ".svg" : ""
        sourceSize: Qt.size(root.size * 2, root.size * 2)
        smooth: true
        visible: root.color === "#ffffff"
    }
    // the colorize effect allocates GPU layers: only for tinted icons
    Loader {
        anchors.fill: img
        active: root.color !== "#ffffff"
        sourceComponent: MultiEffect {
            source: img
            colorization: 1.0
            colorizationColor: root.color
            brightness: 1.0
        }
    }
}
