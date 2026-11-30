// SPDX-License-Identifier: GPL-3.0-or-later
// Big ForlinxOS design tokens. Every color/size used by the UI comes from here.
pragma Singleton
import QtQuick

QtObject {
    id: t

    // ---- active theme -------------------------------------------------------
    property string name: "dark"
    readonly property var p: palettes[name] || palettes.dark

    readonly property color bg: p.bg
    readonly property color bg2: p.bg2
    readonly property color surface: p.surface
    readonly property color surface2: p.surface2
    readonly property color border: p.border
    readonly property color text: p.text
    readonly property color textDim: p.textDim
    readonly property color accent: p.accent
    readonly property color accent2: p.accent2
    readonly property color glow: p.glow
    readonly property color ok: p.ok
    readonly property color warn: p.warn
    readonly property color danger: p.danger
    readonly property real cardOpacity: p.cardOpacity
    readonly property int focusWidth: name === "contrast" ? 6 : 3
    readonly property string font: name === "retro" ? "JetBrains Mono" : "Inter"
    readonly property string monoFont: "JetBrains Mono"

    readonly property var palettes: ({
        dark: {
            bg: "#070b16", bg2: "#0f1730", surface: "#141d36", surface2: "#1c2848",
            border: "#2a3963", text: "#eef2ff", textDim: "#93a1c4",
            accent: "#22d3ee", accent2: "#8b5cf6", glow: "#22d3ee",
            ok: "#34d399", warn: "#fbbf24", danger: "#fb7185", cardOpacity: 0.72
        },
        light: {
            bg: "#e9eef8", bg2: "#d7e0f2", surface: "#ffffff", surface2: "#f3f6fc",
            border: "#c3cde3", text: "#0d1530", textDim: "#4b587a",
            accent: "#0062ff", accent2: "#7c3aed", glow: "#0062ff",
            ok: "#0f9d6a", warn: "#b7791f", danger: "#d1344b", cardOpacity: 0.9
        },
        gamer: {
            bg: "#05040a", bg2: "#120a1f", surface: "#130f20", surface2: "#1d1630",
            border: "#3a2a5c", text: "#f7f3ff", textDim: "#a99cc7",
            accent: "#39ff88", accent2: "#ff2bd6", glow: "#39ff88",
            ok: "#39ff88", warn: "#ffd93b", danger: "#ff3b6b", cardOpacity: 0.7
        },
        retro: {
            bg: "#140e09", bg2: "#2a1a0e", surface: "#22170f", surface2: "#2f2015",
            border: "#5a3d22", text: "#ffe8c2", textDim: "#c9a77c",
            accent: "#ffb000", accent2: "#ff5f1f", glow: "#ffb000",
            ok: "#9ccc65", warn: "#ffca28", danger: "#ff7043", cardOpacity: 0.8
        },
        contrast: {
            bg: "#000000", bg2: "#000000", surface: "#000000", surface2: "#101010",
            border: "#ffffff", text: "#ffffff", textDim: "#ffffff",
            accent: "#ffff00", accent2: "#00ffff", glow: "#ffff00",
            ok: "#00ff00", warn: "#ffff00", danger: "#ff5050", cardOpacity: 1.0
        }
    })

    // ---- scale -----------------------------------------------------------------
    // Layout is designed for 1920x1080 and scales to 800x480 ... 4K.
    property real scale: 1.0
    function px(v) { return Math.round(v * scale) }

    readonly property int radius: px(22)
    readonly property int radiusSmall: px(12)
    readonly property int gap: px(24)
    readonly property int margin: px(64)

    readonly property int fontHuge: px(64)
    readonly property int fontTitle: px(40)
    readonly property int fontLarge: px(30)
    readonly property int fontBody: px(24)
    readonly property int fontSmall: px(19)

    // ---- motion ----------------------------------------------------------------
    property bool animations: true
    readonly property int fast: animations ? 140 : 0
    readonly property int normal: animations ? 240 : 0
    readonly property int slow: animations ? 480 : 0
    // Motion system (docs/ux/08-MOTION-DESIGN.md): one duration per kind of
    // interaction; all of them 0 with Settings › Animations off.
    readonly property int mFocus: animations ? 120 : 0        // focus ring, highlight
    readonly property int mCard: animations ? 170 : 0         // card grows when selected
    readonly property int mCarousel: animations ? 240 : 0     // carousel scroll
    readonly property int mMenu: animations ? 240 : 0         // panels and menus
    readonly property int mBackdrop: animations ? 420 : 0     // wallpaper crossfade + settle
    readonly property int mPage: animations ? 280 : 0         // page transitions
    readonly property int mLaunch: animations ? 450 : 0       // starting a game
    readonly property int mDetail: animations ? 260 : 0       // details re-reveal
    readonly property int easeOut: Easing.OutCubic            // standard: decelerate into place
    readonly property int easeEmph: Easing.OutQuint           // emphasized entries
}
