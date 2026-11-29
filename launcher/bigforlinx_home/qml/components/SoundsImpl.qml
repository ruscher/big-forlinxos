// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtMultimedia

Item {
    SoundEffect { id: sMove; source: "../sounds/move.wav"; volume: 0.35 }
    SoundEffect { id: sSelect; source: "../sounds/select.wav"; volume: 0.45 }
    SoundEffect { id: sBack; source: "../sounds/back.wav"; volume: 0.4 }
    function move() { sMove.play() }
    function select() { sSelect.play() }
    function back() { sBack.play() }
}
