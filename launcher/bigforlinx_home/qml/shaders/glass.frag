// SPDX-License-Identifier: GPL-3.0-or-later
// Glass card for the home screen, in one pass (cheap on the Mali-G52):
// the frosted background behind the card (a blurred copy of the wallpaper,
// looked up at this pixel's place on the screen), the card's abstract art
// fading toward the text, a sheen on top, a rounded edge with a thin light
// rim and, when focused, a light that runs around the border plus a soft
// reflection sweeping across the glass.
// Build: tools/build-shaders.sh (qsb) -> glass.frag.qsb
#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 tint;        // card colors (top, bottom)
    vec4 tint2;
    vec2 size;        // card size, pixels
    vec2 viewport;    // window size, device pixels
    float radius;     // corner radius, pixels
    float selected;   // 0..1 (animated)
    float time;       // seconds, runs while focused
    float artAlpha;   // how much of the art shows
    float flipY;      // 1 when gl_FragCoord starts at the bottom (OpenGL)
    float dim;        // 1 normal, less for a disabled card
};

layout(binding = 1) uniform sampler2D frost;
layout(binding = 2) uniform sampler2D art;

float roundedBox(vec2 p, vec2 b, float r)
{
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

void main()
{
    vec2 uv = qt_TexCoord0;
    vec2 p = (uv - 0.5) * size;
    float d = roundedBox(p, size * 0.5, radius);   // < 0 inside, pixels
    float inside = clamp(0.5 - d, 0.0, 1.0);
    if (inside <= 0.0) {
        fragColor = vec4(0.0);
        return;
    }

    // the wallpaper behind this pixel, frosted
    vec2 s = gl_FragCoord.xy / viewport;
    if (flipY > 0.5)
        s.y = 1.0 - s.y;
    vec3 bg = texture(frost, s).rgb;

    // glass body: the background lifted and tinted with the card's colors
    vec3 tintc = mix(tint.rgb, tint2.rgb, uv.y);
    vec3 col = bg * 0.80 + tintc * 0.13 + vec3(0.03);

    // abstract art: strong at the top, fading under the title
    vec3 a = texture(art, uv).rgb;
    float am = artAlpha * mix(0.85, 0.06, smoothstep(0.18, 0.92, uv.y));
    col = mix(col, a, am);

    // readable text at the bottom; a sheen at the top
    col *= mix(1.0, 0.58, smoothstep(0.50, 1.0, uv.y));
    col += vec3(0.09) * (1.0 - smoothstep(0.0, 0.42, uv.y));

    // reflection sweeping across the glass while focused
    float diag = uv.x * 0.8 + uv.y * 0.6;
    float pos = fract(time * 0.22) * 2.8 - 0.7;
    float band = exp(-pow((diag - pos) * 6.0, 2.0));
    col += vec3(1.0) * band * 0.13 * selected;

    // rim: a thin light edge, brighter where the light comes from (top left)
    float rim = smoothstep(1.6, 0.0, abs(d + 0.9));
    float light = 0.30 + 0.70 * clamp(1.15 - (uv.y * 0.85 + uv.x * 0.35), 0.0, 1.0);
    col = mix(col, vec3(1.0), rim * mix(0.30 * light, 0.70, selected));

    // the light running around the border (two arcs, opposite each other)
    float ang = atan(p.y * size.x / size.y, p.x);
    float ph = time * 1.7;
    float d1 = abs(mod(ang - ph + 3.14159265, 6.2831853) - 3.14159265);
    float d2 = abs(mod(ang - ph, 6.2831853) - 3.14159265);
    float arcs = exp(-d1 * d1 * 5.0) + 0.55 * exp(-d2 * d2 * 7.0);
    float ring = smoothstep(4.5, 0.0, abs(d + 2.0));
    vec3 shine = mix(tint.rgb, vec3(1.0), 0.55);
    col += shine * arcs * ring * 1.35 * selected;
    // and its glow spilling into the glass
    col += tint.rgb * arcs * exp(d / 22.0) * 0.30 * selected;

    fragColor = vec4(col * dim, 1.0) * inside * qt_Opacity;
}
