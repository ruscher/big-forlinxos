// The boot splash, continued while the launcher loads: the same picture as
// the Plymouth theme's last frame (rootfs/overlay/usr/share/plymouth/themes/
// bigforlinx/bigforlinx.script), drawn with its images at the same places,
// so the screen goes from Plymouth to the launcher without a black gap.
// Animators run on the render thread: they keep moving while Python is busy
// loading the main window.
import QtQuick

Rectangle {
    id: root
    // splashTheme: URL of the Plymouth theme folder, with a trailing "/"
    readonly property real s: Math.max(0.1, Math.min(width / 1920, height / 1080))
    gradient: Gradient {
        GradientStop { position: 0; color: Qt.rgba(0.016, 0.027, 0.055, 1) }
        GradientStop { position: 1; color: "black" }
    }

    Image {
        id: logo
        source: splashTheme + "logo.png"
        width: Math.round(sourceSize.width * root.s)
        height: Math.round(sourceSize.height * root.s)
        x: Math.round(root.width / 2 - width / 2)
        y: Math.round(root.height * 0.42 - height / 2)
        smooth: true
        mipmap: true
    }

    Item {
        id: bar
        width: Math.round(440 * root.s)
        height: Math.round(6 * root.s)
        x: Math.round(root.width / 2 - width / 2)
        y: Math.round(logo.y + logo.height + 28 * root.s)
        clip: true
        // Plymouth quit with the bar full: it stays full, with light sweeping across
        Image { anchors.fill: parent; source: splashTheme + "bar-fill.png"; smooth: true }
        Rectangle {
            id: sweep
            width: parent.width / 4
            height: parent.height
            x: -width
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "#00ffffff" }
                GradientStop { position: 0.5; color: "#90ffffff" }
                GradientStop { position: 1; color: "#00ffffff" }
            }
            XAnimator on x {
                from: -sweep.width; to: bar.width
                duration: 1400; loops: Animation.Infinite
                easing.type: Easing.InOutQuad
            }
        }
    }

    Row {
        id: status
        spacing: Math.round(14 * root.s)
        x: Math.round(root.width / 2 - width / 2)
        y: Math.round(bar.y + bar.height + 30 * root.s)
        Image {
            id: spinner
            source: splashTheme + "spinner-00.png"
            width: Math.round(sourceSize.width * root.s)
            height: width
            smooth: true
            RotationAnimator on rotation {
                from: 0; to: 360; duration: 1200; loops: Animation.Infinite
            }
        }
        Text {
            anchors.verticalCenter: spinner.verticalCenter
            text: qsTr("Starting Big ForlinxOS")
            color: Qt.rgba(0.80, 0.84, 0.90, 1)
            font.family: "Sans"
            font.pixelSize: Math.round(Math.max(11, 17 * root.s) * 96 / 72)   // Plymouth's "Sans 17" (points)
        }
    }
}
