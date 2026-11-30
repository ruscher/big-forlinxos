// SPDX-License-Identifier: GPL-3.0-or-later
// An Xbox-layout controller drawn live: buttons light up, triggers fill,
// the sticks' dots move. `highlight` pulses the part the assistant asks for;
// `mapped` marks the parts already captured.
import QtQuick
import ".."

Item {
    id: pad
    property var state: ({})
    property string highlight: ""
    property var mapped: []
    implicitWidth: Theme.px(900)
    implicitHeight: Theme.px(560)

    readonly property color body: Theme.name === "light" ? "#d7dce6" : "#1d2433"
    readonly property color edge: Theme.name === "light" ? "#aab3c4" : "#3a4458"
    readonly property color lit: Theme.accent

    function v(t) { return pad.state[t] || 0 }
    function isMapped(t) { return pad.mapped.indexOf(t) >= 0 }

    // pulsing ring around the part the assistant asks for
    component Pulse: Rectangle {
        property bool on: false
        anchors.centerIn: parent
        width: parent.width + Theme.px(22); height: parent.height + Theme.px(22)
        radius: Math.min(width, height) / 2
        color: "transparent"
        border.width: Theme.px(5)
        border.color: Theme.accent
        visible: on
        SequentialAnimation on opacity {
            running: parent.visible && Theme.animations
            loops: Animation.Infinite
            NumberAnimation { from: 1; to: 0.25; duration: 520; easing.type: Easing.InOutQuad }
            NumberAnimation { from: 0.25; to: 1; duration: 520; easing.type: Easing.InOutQuad }
        }
    }
    component Btn: Rectangle {
        id: b
        property string target: ""
        property string label: ""
        property color tone: pad.edge
        width: Theme.px(64); height: width; radius: width / 2
        color: pad.v(target) > 0.5 ? tone : Qt.darker(pad.body, 1.25)
        border.width: Theme.px(3)
        border.color: pad.isMapped(target) ? Theme.ok : tone
        scale: pad.v(target) > 0.5 ? 0.9 : 1
        Behavior on scale { NumberAnimation { duration: 60 } }
        Text {
            anchors.centerIn: parent
            text: b.label
            color: pad.v(b.target) > 0.5 ? "#ffffff" : b.tone
            font { family: Theme.font; pixelSize: b.height * 0.42; weight: Font.Black }
        }
        Pulse { on: pad.highlight === b.target }
    }
    component Trigger: Item {
        id: tr
        property string target: ""
        property string label: ""
        width: Theme.px(120); height: Theme.px(70)
        Rectangle {
            id: frame
            anchors.fill: parent
            radius: Theme.px(16)
            color: Qt.darker(pad.body, 1.25)
            border.width: Theme.px(3)
            border.color: pad.isMapped(tr.target) ? Theme.ok : pad.edge
            clip: true
            Rectangle {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: parent.height * pad.v(tr.target)
                color: pad.lit
                opacity: 0.85
            }
            Text {
                anchors.centerIn: parent
                text: tr.label
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.px(26); weight: Font.Bold }
            }
        }
        Pulse { on: pad.highlight === tr.target; radius: Theme.px(24) }
    }
    component Stick: Item {
        id: st
        property string x_: ""
        property string y_: ""
        property string click: ""
        width: Theme.px(130); height: width
        Rectangle {
            anchors.fill: parent
            radius: width / 2
            color: Qt.darker(pad.body, 1.4)
            border.width: Theme.px(3)
            border.color: pad.v(st.click) > 0.5 ? pad.lit
                         : (pad.isMapped(st.x_) && pad.isMapped(st.y_) ? Theme.ok : pad.edge)
        }
        Rectangle {
            width: parent.width * 0.5; height: width; radius: width / 2
            x: (parent.width - width) / 2 + pad.v(st.x_) * parent.width * 0.25
            y: (parent.height - height) / 2 + pad.v(st.y_) * parent.height * 0.25
            color: pad.v(st.click) > 0.5 ? pad.lit : pad.edge
            border.width: Theme.px(2)
            border.color: Qt.lighter(pad.edge, 1.3)
        }
        Pulse { on: pad.highlight === st.x_ || pad.highlight === st.y_ || pad.highlight === st.click }
        // the direction asked: right for the X axis, down for the Y axis
        Text {
            visible: pad.highlight === st.x_ || pad.highlight === st.y_
            anchors.centerIn: parent
            anchors.horizontalCenterOffset: pad.highlight === st.x_ ? parent.width * 0.75 : 0
            anchors.verticalCenterOffset: pad.highlight === st.y_ ? parent.height * 0.75 : 0
            text: pad.highlight === st.x_ ? "▶" : "▼"
            color: Theme.accent
            font.pixelSize: Theme.px(40)
        }
    }
    component Dir: Rectangle {
        id: dr
        property string target: ""
        property string arrow: ""
        width: Theme.px(52); height: width
        radius: Theme.px(8)
        color: pad.v(target) > 0.5 ? pad.lit : Qt.darker(pad.body, 1.25)
        border.width: Theme.px(3)
        border.color: pad.isMapped(target) ? Theme.ok : pad.edge
        Text { anchors.centerIn: parent; text: dr.arrow; color: Theme.text; font.pixelSize: Theme.px(22) }
        Pulse { on: pad.highlight === dr.target; radius: Theme.px(12) }
    }

    // ---- shoulders ----
    Trigger { target: "lt"; label: "LT"; x: pad.width * 0.13; y: 0 }
    Trigger { target: "rt"; label: "RT"; x: pad.width * 0.87 - width; y: 0 }
    Rectangle {
        id: lb
        x: pad.width * 0.10; y: Theme.px(84)
        width: Theme.px(190); height: Theme.px(44); radius: height / 2
        color: pad.v("lb") > 0.5 ? pad.lit : Qt.darker(pad.body, 1.25)
        border.width: Theme.px(3); border.color: pad.isMapped("lb") ? Theme.ok : pad.edge
        Text { anchors.centerIn: parent; text: "LB"; color: Theme.text; font { family: Theme.font; pixelSize: Theme.px(24); weight: Font.Bold } }
        Pulse { on: pad.highlight === "lb"; radius: height }
    }
    Rectangle {
        x: pad.width * 0.90 - width; y: Theme.px(84)
        width: Theme.px(190); height: Theme.px(44); radius: height / 2
        color: pad.v("rb") > 0.5 ? pad.lit : Qt.darker(pad.body, 1.25)
        border.width: Theme.px(3); border.color: pad.isMapped("rb") ? Theme.ok : pad.edge
        Text { anchors.centerIn: parent; text: "RB"; color: Theme.text; font { family: Theme.font; pixelSize: Theme.px(24); weight: Font.Bold } }
        Pulse { on: pad.highlight === "rb"; radius: height }
    }

    // ---- body ----
    Rectangle {
        id: shell
        x: pad.width * 0.06; y: Theme.px(118)
        width: pad.width * 0.88; height: Theme.px(300)
        radius: height / 2
        color: pad.body
        border.width: Theme.px(3)
        border.color: pad.edge
    }
    Rectangle {     // grips
        x: pad.width * 0.08; y: Theme.px(260); width: pad.width * 0.24; height: Theme.px(290)
        radius: width / 2; color: pad.body; border.width: Theme.px(3); border.color: pad.edge; rotation: 18; z: -1
    }
    Rectangle {
        x: pad.width * 0.68; y: Theme.px(260); width: pad.width * 0.24; height: Theme.px(290)
        radius: width / 2; color: pad.body; border.width: Theme.px(3); border.color: pad.edge; rotation: -18; z: -1
    }

    Stick { x_: "lx"; y_: "ly"; click: "ls"; x: pad.width * 0.17; y: Theme.px(150) }
    Stick { x_: "rx"; y_: "ry"; click: "rs"; x: pad.width * 0.60; y: Theme.px(270) }

    // d-pad
    Item {
        x: pad.width * 0.30; y: Theme.px(262)
        width: Theme.px(156); height: width
        Dir { target: "dpup"; arrow: "▲"; anchors.horizontalCenter: parent.horizontalCenter; anchors.top: parent.top }
        Dir { target: "dpdown"; arrow: "▼"; anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom }
        Dir { target: "dpleft"; arrow: "◀"; anchors.verticalCenter: parent.verticalCenter; anchors.left: parent.left }
        Dir { target: "dpright"; arrow: "▶"; anchors.verticalCenter: parent.verticalCenter; anchors.right: parent.right }
    }

    // face buttons (Xbox colors and places)
    Item {
        x: pad.width * 0.70; y: Theme.px(138)
        width: Theme.px(190); height: width
        Btn { target: "y"; label: "Y"; tone: "#eab308"; anchors.horizontalCenter: parent.horizontalCenter; anchors.top: parent.top }
        Btn { target: "a"; label: "A"; tone: "#22c55e"; anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom }
        Btn { target: "x"; label: "X"; tone: "#3b82f6"; anchors.verticalCenter: parent.verticalCenter; anchors.left: parent.left }
        Btn { target: "b"; label: "B"; tone: "#ef4444"; anchors.verticalCenter: parent.verticalCenter; anchors.right: parent.right }
    }

    // back, guide, start
    Btn { target: "back"; label: "⧉"; width: Theme.px(46); x: pad.width * 0.40; y: Theme.px(190) }
    Btn { target: "guide"; label: "⌂"; width: Theme.px(70); tone: Theme.accent; x: (pad.width - width) / 2; y: Theme.px(150) }
    Btn { target: "start"; label: "≡"; width: Theme.px(46); x: pad.width * 0.60 - width; y: Theme.px(190) }
}
