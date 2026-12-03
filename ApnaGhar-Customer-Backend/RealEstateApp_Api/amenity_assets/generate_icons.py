"""Generates the original amenity icon set (SVG, 64x64, one gradient tile per category + a white glyph).

All artwork here is original work created for ApnaGhar; no third-party icon, image or font is used, so there is no
attribution requirement. Run:  python generate_icons.py   (writes <category-slug>/<icon-slug>.svg next to this file)
"""
import os

W, Y = '#FFFFFF', '#FDE047'
# category slug -> (gradient start, gradient end, dark colour used for glyph details)
CATS = {
    'basic': ('#3B82F6', '#1D4ED8', '#1E40AF'),
    'security': ('#8B5CF6', '#6D28D9', '#5B21B6'),
    'sports': ('#FB923C', '#EA580C', '#C2410C'),
    'lifestyle': ('#F472B6', '#DB2777', '#9D174D'),
    'eco-friendly': ('#4ADE80', '#16A34A', '#166534'),
    'commercial': ('#22D3EE', '#0891B2', '#155E75'),
    'premium': ('#FBBF24', '#D97706', '#92400E'),
}


def s(color=W, w=3):
    return f'stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" fill="none"'


# glyph(c) -> svg fragment drawn on a 64x64 canvas (c = dark detail colour of the category)
G = {
    # ---- basic
    'car-parking': ('basic', lambda c: f'<path d="M24 47V17h10a10 10 0 010 20H24" {s(W, 5)}/>'),
    'lift': ('basic', lambda c: f'<rect x="19" y="15" width="26" height="34" rx="3" fill="{W}"/><path d="M32 17v30" stroke="{c}" stroke-width="2"/><polygon points="25.5,24 21.5,30 29.5,30" fill="{c}"/><polygon points="38.5,40 34.5,34 42.5,34" fill="{c}"/>'),
    'water-supply': ('basic', lambda c: f'<path d="M32 14c7 9 12 14 12 21a12 12 0 01-24 0c0-7 5-12 12-21z" fill="{W}"/><path d="M26 36a6 6 0 006 6" {s(c)}/>'),
    'intercom': ('basic', lambda c: f'<rect x="22" y="14" width="20" height="36" rx="5" fill="{W}"/><circle cx="32" cy="24" r="5" fill="{c}"/>' + ''.join(f'<circle cx="{x}" cy="{y}" r="2" fill="{c}"/>' for x in (27, 32, 37) for y in (36, 42))),
    'maintenance-staff': ('basic', lambda c: f'<path d="M41 15a10 10 0 00-9 14L18 43a4.2 4.2 0 006 6l14-14a10 10 0 0013-9l-6 5-6-2-2-6z" fill="{W}"/>'),
    # ---- security
    'cctv-surveillance': ('security', lambda c: f'<rect x="13" y="22" width="28" height="16" rx="4" fill="{W}"/><circle cx="27" cy="30" r="4.5" fill="{c}"/><path d="M41 27l10-4v16l-10-4z" fill="{W}"/><path d="M20 38v9" {s(W, 4)}/>'),
    'fire-fighting': ('security', lambda c: f'<path d="M32 13c2 8 13 12 13 25a13 13 0 01-26 0c0-6 3-10 7-13 0 4 2 6 4 6-1-6 0-12 2-18z" fill="{Y}"/><path d="M32 31c1 6 7 8 7 13a7 7 0 01-14 0c0-4 3-6 7-13z" fill="{W}"/>'),
    'video-door-phone': ('security', lambda c: f'<rect x="20" y="14" width="24" height="36" rx="5" fill="{W}"/><rect x="24" y="19" width="16" height="12" rx="2" fill="{c}"/><circle cx="32" cy="41" r="4.5" fill="{Y}"/>'),
    'gated-community': ('security', lambda c: f'<path d="M14 48V20M50 48V20" {s(W, 5)}/><path d="M22 48V28M29 48V28M35 48V28M42 48V28" {s(Y, 3)}/><path d="M13 48h38M14 28h36" {s(W, 4)}/>'),
    'smoke-detector': ('security', lambda c: f'<circle cx="32" cy="34" r="16" fill="{W}"/><circle cx="32" cy="34" r="7" fill="{c}"/><circle cx="32" cy="34" r="2.5" fill="{Y}"/><path d="M20 20l-4-4M44 20l4-4M32 15v-5" {s(Y, 3)}/>'),
    # ---- sports
    'badminton-court': ('sports', lambda c: f'<path d="M21 17l6 20h10l6-20" fill="{W}"/><path d="M27 20l3 17M37 20l-3 17" stroke="{c}" stroke-width="2"/><circle cx="32" cy="43" r="7" fill="{Y}"/>'),
    'tennis-court': ('sports', lambda c: f'<circle cx="32" cy="32" r="17" fill="{Y}"/><path d="M18 21c9 4 9 18 0 22M46 21c-9 4-9 18 0 22" {s(W, 3)}/>'),
    'basketball-court': ('sports', lambda c: f'<circle cx="32" cy="32" r="17" fill="{W}"/><path d="M15 32h34M32 15v34M20 20c6 5 6 19 0 24M44 20c-6 5-6 19 0 24" {s(c, 2.5)}/>'),
    'cricket-net-practice': ('sports', lambda c: f'<path d="M39 13l9 9-19 19-9-9z" fill="{W}"/><path d="M26 38l-9 9 4 4 9-9z" fill="{Y}"/><circle cx="46" cy="46" r="5.5" fill="{Y}"/>'),
    'jogging-track': ('sports', lambda c: f'<circle cx="39" cy="16" r="5.5" fill="{W}"/><path d="M37 25l-9 11 8 6-2 10M28 36l-9-3M37 25l11 6" {s(W, 4.5)}/>'),
    'yoga-meditation-area': ('sports', lambda c: f'<circle cx="32" cy="17" r="5.5" fill="{W}"/><path d="M32 24v11M16 38c9 0 11-7 16-7s7 7 16 7M19 48c7-5 19-5 26 0" {s(W, 4.5)}/>'),
    'indoor-games-room': ('sports', lambda c: f'<rect x="17" y="17" width="30" height="30" rx="7" fill="{W}"/>' + ''.join(f'<circle cx="{x}" cy="{y}" r="2.8" fill="{c}"/>' for x, y in ((25, 25), (39, 25), (32, 32), (25, 39), (39, 39)))),
    # ---- lifestyle
    'amphitheatre': ('lifestyle', lambda c: f'<path d="M11 42a21 21 0 0142 0z" fill="{W}"/><path d="M19 42a13 13 0 0126 0" {s(c, 3)}/><path d="M26 42a6 6 0 0112 0" {s(Y, 3)}/><path d="M11 48h42" {s(W, 3.5)}/>'),
    'mini-theatre': ('lifestyle', lambda c: f'<rect x="13" y="16" width="38" height="24" rx="3.5" fill="{W}"/><path d="M28 22l11 6-11 6z" fill="{c}"/><path d="M19 47h26" {s(Y, 4.5)}/>'),
    'party-hall': ('lifestyle', lambda c: f'<circle cx="32" cy="35" r="15" fill="{W}"/><path d="M17 35h30M32 20v30M22 25c6 4 14 4 20 0M22 45c6-4 14-4 20 0" stroke="{c}" stroke-width="2" fill="none"/><path d="M32 13v7" {s(Y, 3.5)}/>'),
    'library-reading-room': ('lifestyle', lambda c: f'<rect x="15" y="20" width="9" height="28" rx="1.5" fill="{W}"/><rect x="26" y="15" width="9" height="33" rx="1.5" fill="{Y}"/><path d="M38 24l9-2 6 25-9 2z" fill="{W}"/>'),
    'senior-citizen-zone': ('lifestyle', lambda c: f'<circle cx="27" cy="17" r="5.5" fill="{W}"/><path d="M27 25v13l-4 10M27 38l7 10M27 30l9 3M40 32v16" {s(W, 4.5)}/>'),
    'pet-park': ('lifestyle', lambda c: f'<ellipse cx="32" cy="41" rx="11" ry="8.5" fill="{W}"/>' + ''.join(f'<circle cx="{x}" cy="{y}" r="4.2" fill="{W}"/>' for x, y in ((19, 31), (27, 21), (37, 21), (45, 31)))),
    # ---- eco-friendly & smart
    'solar-panels': ('eco-friendly', lambda c: f'<path d="M12 48l7-19h30l7 19z" fill="{W}"/><path d="M23 29l-3 19M34 29v19M45 29l3 19M16 39h32" stroke="{c}" stroke-width="2"/><circle cx="46" cy="17" r="6" fill="{Y}"/>'),
    'rainwater-harvesting': ('eco-friendly', lambda c: f'<path d="M19 33a9 9 0 013-17 11 11 0 0121 2 8 8 0 011 15z" fill="{W}"/><path d="M23 41l-2 7M32 41l-2 7M41 41l-2 7" {s(Y, 3.5)}/>'),
    'sewage-treatment-plant': ('eco-friendly', lambda c: f'<rect x="14" y="17" width="36" height="31" rx="5" fill="{W}"/><path d="M14 33c5-5 9 5 18 0s13 5 18 0v10a5 5 0 01-5 5H19a5 5 0 01-5-5z" fill="{Y}"/>'),
    'ev-charging-station': ('eco-friendly', lambda c: f'<circle cx="32" cy="32" r="19" fill="{W}"/><path d="M36 15L21 36h10l-4 13 16-22H33z" fill="{c}"/>'),
    'smart-home-automation': ('eco-friendly', lambda c: f'<path d="M13 33L32 15l19 18v17H13z" fill="{W}"/><path d="M24 39a11 11 0 0116 0M28 43.5a5.5 5.5 0 018 0" {s(c, 3)}/><circle cx="32" cy="47.5" r="2.2" fill="{c}"/>'),
    'waste-segregation': ('eco-friendly', lambda c: f'<path d="M15 25h15l-1.5 23h-12z" fill="{W}"/><path d="M34 25h15l-1.5 23h-12z" fill="{Y}"/><path d="M13 20h19M32 20h19" {s(W, 3.5)}/>'),
    # ---- commercial & convenience
    'commercial-space': ('commercial', lambda c: f'<rect x="16" y="13" width="24" height="36" rx="2.5" fill="{W}"/><rect x="40" y="27" width="9" height="22" rx="1.5" fill="{Y}"/>' + ''.join(f'<rect x="{x}" y="{y}" width="6" height="5" rx="1" fill="{c}"/>' for x in (21, 30) for y in (19, 28, 37)) + f'<rect x="43" y="32" width="3" height="3" fill="{c}"/>'),
    'convenience-store': ('commercial', lambda c: f'<path d="M13 25l4-9h30l4 9z" fill="{Y}"/><rect x="15" y="25" width="34" height="22" fill="{W}"/><rect x="27" y="33" width="10" height="14" fill="{c}"/>'),
    'atm': ('commercial', lambda c: f'<rect x="17" y="13" width="30" height="38" rx="4.5" fill="{W}"/><rect x="22" y="19" width="20" height="12" rx="2" fill="{c}"/><rect x="22" y="36" width="20" height="4.5" rx="2" fill="{Y}"/><rect x="26" y="44" width="12" height="3.5" rx="1.7" fill="{c}"/>'),
    'co-working-space': ('commercial', lambda c: f'<rect x="19" y="18" width="26" height="18" rx="2.5" fill="{W}"/><path d="M13 42h38l-3.5 6h-31z" fill="{Y}"/>'),
    'conference-room': ('commercial', lambda c: f'<ellipse cx="32" cy="32" rx="15" ry="8.5" fill="{W}"/>' + ''.join(f'<circle cx="{x}" cy="{y}" r="3.8" fill="{Y}"/>' for x, y in ((32, 17), (32, 47), (15, 32), (49, 32)))),
    'food-court': ('commercial', lambda c: f'<path d="M18 14v11a4.5 4.5 0 009 0V14M22.5 14v36" {s(W, 3.5)}/><path d="M43 14c-6 4-6 15-1.5 19V50" {s(Y, 4)}/>'),
    'medical-store': ('commercial', lambda c: f'<rect x="15" y="15" width="34" height="34" rx="9" fill="{W}"/><path d="M32 22v20M22 32h20" {s(c, 6.5)}/>'),
    # ---- premium & luxury
    'concierge-service': ('premium', lambda c: f'<path d="M15 42a17 17 0 0134 0z" fill="{W}"/><rect x="13" y="42" width="38" height="6" rx="3" fill="{Y}"/><circle cx="32" cy="21" r="3.2" fill="{W}"/>'),
    'rooftop-lounge': ('premium', lambda c: f'<path d="M15 16h34L32 35z" fill="{W}"/><path d="M32 35v12M23 47h18" {s(W, 4)}/><circle cx="43" cy="17" r="4.5" fill="{Y}"/>'),
    'spa-sauna': ('premium', lambda c: f'<path d="M32 12c7 7 9 14 0 23-9-9-7-16 0-23z" fill="{W}"/><path d="M14 26c9 0 14 5 18 14-9 2-16-3-18-14zM50 26c-9 0-14 5-18 14 9 2 16-3 18-14z" fill="{Y}"/><path d="M17 49h30" {s(W, 4)}/>'),
    'infinity-pool': ('premium', lambda c: f'<path d="M26 33V17a4.5 4.5 0 019 0M38 33V17a4.5 4.5 0 019 0" {s(W, 3)}/><path d="M13 41c4.5-4.5 9 4.5 13.5 0s9 4.5 13.5 0 9 4.5 13.5 0" {s(W, 4)}/><path d="M13 50c4.5-4.5 9 4.5 13.5 0s9 4.5 13.5 0 9 4.5 13.5 0" {s(Y, 4)}/>'),
    'valet-parking': ('premium', lambda c: f'<circle cx="23" cy="32" r="10" fill="{W}"/><circle cx="23" cy="32" r="4" fill="{c}"/><path d="M33 32h19v8M43 32v8" {s(W, 4.5)}/><circle cx="52" cy="43" r="3" fill="{Y}"/>'),
    'private-theatre': ('premium', lambda c: f'<rect x="13" y="15" width="38" height="20" rx="3.5" fill="{W}"/><path d="M28 20l10 5-10 5z" fill="{c}"/><path d="M17 41h12v8H17zM35 41h12v8H35z" fill="{Y}"/>'),
}


def build(slug_cat, glyph_fn):
    c1, c2, dark = CATS[slug_cat]
    gid = 'grad-' + slug_cat
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">'
        f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient></defs>'
        f'<rect x="2" y="2" width="60" height="60" rx="16" fill="url(#{gid})"/>'
        '<path d="M2 20C2 10 10 2 20 2h24c10 0 18 8 18 18v2C40 14 18 20 2 30z" fill="#FFFFFF" opacity="0.14"/>'
        f'{glyph_fn(dark)}</svg>'
    )


if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    n = 0
    for name, (cat, fn) in G.items():
        d = os.path.join(here, cat)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name + '.svg'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(build(cat, fn))
        n += 1
    print('wrote', n, 'icons')
