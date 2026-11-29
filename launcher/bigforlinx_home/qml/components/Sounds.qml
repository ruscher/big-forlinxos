// SPDX-License-Identifier: GPL-3.0-or-later
// Optional UI sounds. QtMultimedia is loaded only when sounds are enabled.
import QtQuick

Item {
    id: root
    Loader {
        id: impl
        active: settings.sounds
        source: "SoundsImpl.qml"
    }
    function move() { if (impl.item) impl.item.move() }
    function select() { if (impl.item) impl.item.select() }
    function back() { if (impl.item) impl.item.back() }
}
