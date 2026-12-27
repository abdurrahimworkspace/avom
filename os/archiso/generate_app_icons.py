#!/usr/bin/env python3
"""
Generate AVOM OS modern Obsidian + Glass-Squircle SVG application icon suite.
Writes 512x512 icons into os/archiso/airootfs/usr/share/icons/avom/apps/.
Designed for crisp optical clarity at both 32px-36px (Dock / Rofi) and large previews.
"""

from __future__ import annotations

from pathlib import Path

APPS_DIR = Path(__file__).resolve().parent / "airootfs" / "usr" / "share" / "icons" / "avom" / "apps"


def _squircle_shell(
    uid: str,
    rim_start: str,
    rim_end: str,
    glow_color: str,
    glow_cx: str = "50%",
    glow_cy: str = "44%",
    glow_opacity: float = 0.28,
) -> str:
    return f"""  <defs>
    <linearGradient id="{uid}-bg" x1="60" y1="24" x2="452" y2="488" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#1E2238" />
      <stop offset="52%" stop-color="#101320" />
      <stop offset="100%" stop-color="#07080E" />
    </linearGradient>
    <radialGradient id="{uid}-glow" cx="{glow_cx}" cy="{glow_cy}" r="52%">
      <stop offset="0%" stop-color="{glow_color}" stop-opacity="{glow_opacity:.2f}" />
      <stop offset="100%" stop-color="{glow_color}" stop-opacity="0" />
    </radialGradient>
    <linearGradient id="{uid}-rim" x1="40" y1="28" x2="472" y2="484" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{rim_start}" stop-opacity="0.88" />
      <stop offset="50%" stop-color="{rim_end}" stop-opacity="0.34" />
      <stop offset="100%" stop-color="{rim_end}" stop-opacity="0.72" />
    </linearGradient>
    <linearGradient id="{uid}-sheen" x1="256" y1="24" x2="256" y2="210" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.14" />
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.00" />
    </linearGradient>
    <clipPath id="{uid}-clip">
      <rect x="24" y="24" width="464" height="464" rx="116" />
    </clipPath>
  </defs>
  <rect x="24" y="24" width="464" height="464" rx="116" fill="url(#{uid}-bg)" />
  <rect x="24" y="24" width="464" height="464" rx="116" fill="url(#{uid}-glow)" />
  <path d="M24 140 C24 68 74 24 140 24 H372 C438 24 488 68 488 140 V172 C390 120 122 120 24 172 Z" fill="url(#{uid}-sheen)" clip-path="url(#{uid}-clip)" />
  <rect x="27" y="27" width="458" height="458" rx="113" stroke="url(#{uid}-rim)" stroke-width="5" />"""


def _wrap_svg(body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512" fill="none">\n{body}\n</svg>\n'


def icon_launcher() -> str:
    shell = _squircle_shell("lnch", "#C4B5FD", "#6D28D9", "#A78BFA", glow_cy="50%", glow_opacity=0.34)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="lnch-chev" x1="256" y1="92" x2="256" y2="420" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#FFFFFF" />
      <stop offset="100%" stop-color="#CBD5E1" />
    </linearGradient>
    <linearGradient id="lnch-core" x1="176" y1="256" x2="336" y2="256" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#DDD6FE" />
      <stop offset="50%" stop-color="#A78BFA" />
      <stop offset="100%" stop-color="#7DD3FC" />
    </linearGradient>
  </defs>
  <path d="M116 232 L256 92 L396 232 H346 L256 142 L166 232 Z" fill="url(#lnch-chev)" />
  <path d="M116 280 H166 L256 370 L346 280 H396 L256 420 Z" fill="url(#lnch-chev)" />
  <line x1="168" y1="256" x2="344" y2="256" stroke="url(#lnch-core)" stroke-width="11" stroke-linecap="round" />
  <g transform="translate(256 256)" fill="#A78BFA">
    <path d="M0 -42 L9 -15 L0 0 L-9 -15 Z" />
    <path d="M0 -42 L9 -15 L0 0 L-9 -15 Z" transform="rotate(60)" />
    <path d="M0 -42 L9 -15 L0 0 L-9 -15 Z" transform="rotate(120)" />
    <path d="M0 -42 L9 -15 L0 0 L-9 -15 Z" transform="rotate(180)" />
    <path d="M0 -42 L9 -15 L0 0 L-9 -15 Z" transform="rotate(240)" />
    <path d="M0 -42 L9 -15 L0 0 L-9 -15 Z" transform="rotate(300)" />
    <circle cx="0" cy="0" r="11" fill="#F5F5F3" />
  </g>""")


def icon_browser() -> str:
    shell = _squircle_shell("brw", "#7DD3FC", "#8B5CF6", "#38BDF8", glow_cy="50%", glow_opacity=0.30)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="brw-ring" x1="120" y1="120" x2="392" y2="392" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#7DD3FC" />
      <stop offset="50%" stop-color="#818CF8" />
      <stop offset="100%" stop-color="#A78BFA" />
    </linearGradient>
    <linearGradient id="brw-north" x1="256" y1="158" x2="338" y2="278" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#E0F2FE" />
      <stop offset="100%" stop-color="#38BDF8" />
    </linearGradient>
    <linearGradient id="brw-south" x1="174" y1="236" x2="256" y2="354" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#A78BFA" />
      <stop offset="100%" stop-color="#4C1D95" />
    </linearGradient>
  </defs>
  <circle cx="256" cy="256" r="136" fill="#0D1324" fill-opacity="0.72" stroke="url(#brw-ring)" stroke-width="26" />
  <circle cx="256" cy="256" r="96" stroke="#FFFFFF" stroke-opacity="0.14" stroke-width="4" />
  <path d="M336 176 L278 278 L234 234 Z" fill="url(#brw-north)" />
  <path d="M176 336 L234 234 L278 278 Z" fill="url(#brw-south)" />
  <circle cx="256" cy="256" r="20" fill="#0B0E18" stroke="#F5F5F3" stroke-width="9" />""")


def icon_files() -> str:
    shell = _squircle_shell("fil", "#C4B5FD", "#6D28D9", "#8B5CF6", glow_cy="52%", glow_opacity=0.28)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="fil-back" x1="100" y1="128" x2="412" y2="376" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#7C3AED" />
      <stop offset="100%" stop-color="#4C1D95" />
    </linearGradient>
    <linearGradient id="fil-front" x1="100" y1="194" x2="412" y2="394" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#C4B5FD" stop-opacity="0.96" />
      <stop offset="55%" stop-color="#8B5CF6" stop-opacity="0.92" />
      <stop offset="100%" stop-color="#5B21B6" stop-opacity="0.96" />
    </linearGradient>
  </defs>
  <path d="M100 162 C100 140 118 124 140 124 H212 C226 124 236 130 245 141 L262 162 H376 C398 162 414 178 414 200 V340 C414 362 396 380 374 380 H140 C118 380 100 362 100 340 Z" fill="url(#fil-back)" />
  <rect x="128" y="172" width="256" height="46" rx="14" fill="#F5F5F3" fill-opacity="0.88" />
  <rect x="98" y="196" width="316" height="188" rx="34" fill="url(#fil-front)" stroke="#EDE9FE" stroke-opacity="0.55" stroke-width="5" />
  <rect x="196" y="274" width="120" height="22" rx="11" fill="#F5F5F3" fill-opacity="0.90" />""")


def icon_terminal() -> str:
    shell = _squircle_shell("trm", "#A78BFA", "#34D399", "#A78BFA", glow_cy="52%", glow_opacity=0.28)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="trm-card" x1="88" y1="108" x2="424" y2="404" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#191D32" />
      <stop offset="100%" stop-color="#090B14" />
    </linearGradient>
    <linearGradient id="trm-prompt" x1="136" y1="210" x2="226" y2="338" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#DDD6FE" />
      <stop offset="100%" stop-color="#A78BFA" />
    </linearGradient>
    <linearGradient id="trm-bar" x1="234" y1="318" x2="366" y2="318" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#34D399" />
      <stop offset="100%" stop-color="#7DD3FC" />
    </linearGradient>
  </defs>
  <rect x="84" y="108" width="344" height="296" rx="44" fill="url(#trm-card)" stroke="#A78BFA" stroke-opacity="0.48" stroke-width="5" />
  <line x1="88" y1="176" x2="424" y2="176" stroke="#FFFFFF" stroke-opacity="0.10" stroke-width="4" />
  <circle cx="132" cy="142" r="11" fill="#FB7185" />
  <circle cx="168" cy="142" r="11" fill="#FBBF24" />
  <circle cx="204" cy="142" r="11" fill="#34D399" />
  <path d="M142 222 L212 276 L142 330" stroke="url(#trm-prompt)" stroke-width="28" stroke-linecap="round" stroke-linejoin="round" />
  <rect x="234" y="310" width="128" height="26" rx="13" fill="url(#trm-bar)" />""")


def icon_control_center() -> str:
    shell = _squircle_shell("ctl", "#C4B5FD", "#D4AF6A", "#A78BFA", glow_cy="50%", glow_opacity=0.28)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="ctl-top" x1="96" y1="150" x2="416" y2="226" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#A78BFA" />
      <stop offset="100%" stop-color="#6D28D9" />
    </linearGradient>
    <linearGradient id="ctl-bot" x1="96" y1="286" x2="416" y2="362" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#252B42" />
      <stop offset="100%" stop-color="#171A29" />
    </linearGradient>
  </defs>
  <rect x="96" y="144" width="320" height="84" rx="42" fill="url(#ctl-top)" stroke="#DDD6FE" stroke-opacity="0.55" stroke-width="4" />
  <circle cx="374" cy="186" r="30" fill="#F5F5F3" />
  <circle cx="374" cy="186" r="12" fill="#D4AF6A" />
  <rect x="96" y="284" width="320" height="84" rx="42" fill="url(#ctl-bot)" stroke="#475569" stroke-opacity="0.65" stroke-width="4" />
  <circle cx="138" cy="326" r="30" fill="#A78BFA" />
  <circle cx="138" cy="326" r="12" fill="#0A0B12" />""")


def icon_monitor() -> str:
    shell = _squircle_shell("mon", "#34D399", "#38BDF8", "#34D399", glow_cy="52%", glow_opacity=0.28)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="mon-wave" x1="96" y1="256" x2="416" y2="256" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#34D399" />
      <stop offset="55%" stop-color="#2DD4BF" />
      <stop offset="100%" stop-color="#38BDF8" />
    </linearGradient>
  </defs>
  <rect x="84" y="108" width="344" height="296" rx="44" fill="#0B131E" fill-opacity="0.88" stroke="#34D399" stroke-opacity="0.45" stroke-width="5" />
  <line x1="112" y1="186" x2="400" y2="186" stroke="#34D399" stroke-opacity="0.14" stroke-width="4" />
  <line x1="112" y1="256" x2="400" y2="256" stroke="#34D399" stroke-opacity="0.18" stroke-width="4" />
  <line x1="112" y1="326" x2="400" y2="326" stroke="#34D399" stroke-opacity="0.14" stroke-width="4" />
  <path d="M108 274 H168 L206 168 L254 342 L302 222 L338 274 H392" stroke="url(#mon-wave)" stroke-width="26" stroke-linecap="round" stroke-linejoin="round" />
  <circle cx="392" cy="274" r="18" fill="#F5F5F3" stroke="#38BDF8" stroke-width="7" />""")


def icon_editor() -> str:
    shell = _squircle_shell("edt", "#7DD3FC", "#D4AF6A", "#60A5FA", glow_cy="48%", glow_opacity=0.26)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="edt-doc" x1="112" y1="92" x2="348" y2="412" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#222842" />
      <stop offset="100%" stop-color="#121628" />
    </linearGradient>
    <linearGradient id="edt-pen" x1="252" y1="392" x2="406" y2="238" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#D4AF6A" />
      <stop offset="100%" stop-color="#FDE68A" />
    </linearGradient>
  </defs>
  <path d="M112 126 C112 104 130 88 152 88 H278 L348 158 V376 C348 398 330 416 308 416 H152 C130 416 112 398 112 376 Z" fill="url(#edt-doc)" stroke="#7DD3FC" stroke-opacity="0.48" stroke-width="5" />
  <path d="M278 88 V136 C278 148 288 158 300 158 H348 Z" fill="#7DD3FC" fill-opacity="0.32" />
  <rect x="152" y="182" width="144" height="22" rx="11" fill="#A78BFA" />
  <rect x="152" y="232" width="156" height="22" rx="11" fill="#7DD3FC" />
  <rect x="152" y="282" width="108" height="22" rx="11" fill="#94A3B8" />
  <g transform="translate(332 318) rotate(-42)">
    <rect x="-22" y="-88" width="44" height="156" rx="14" fill="url(#edt-pen)" stroke="#0A0B12" stroke-width="5" />
    <path d="M-22 68 L0 106 L22 68 Z" fill="#F5F5F3" stroke="#0A0B12" stroke-width="4" stroke-linejoin="round" />
  </g>""")


def icon_calculator() -> str:
    shell = _squircle_shell("clc", "#A78BFA", "#7DD3FC", "#A78BFA", glow_cy="54%", glow_opacity=0.28)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="clc-eq" x1="270" y1="270" x2="404" y2="404" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#C4B5FD" />
      <stop offset="100%" stop-color="#7C3AED" />
    </linearGradient>
  </defs>
  <rect x="102" y="102" width="136" height="136" rx="34" fill="#1C2136" stroke="#FFFFFF" stroke-opacity="0.16" stroke-width="4" />
  <rect x="274" y="102" width="136" height="136" rx="34" fill="#1C2136" stroke="#FFFFFF" stroke-opacity="0.16" stroke-width="4" />
  <rect x="102" y="274" width="136" height="136" rx="34" fill="#1C2136" stroke="#FFFFFF" stroke-opacity="0.16" stroke-width="4" />
  <rect x="274" y="274" width="136" height="136" rx="34" fill="url(#clc-eq)" stroke="#EDE9FE" stroke-opacity="0.55" stroke-width="4" />
  <path d="M170 138 V202 M138 170 H202" stroke="#F5F5F3" stroke-width="20" stroke-linecap="round" />
  <path d="M310 170 H374" stroke="#7DD3FC" stroke-width="20" stroke-linecap="round" />
  <path d="M144 316 L196 368 M196 316 L144 368" stroke="#F5F5F3" stroke-width="20" stroke-linecap="round" />
  <path d="M310 326 H374 M310 362 H374" stroke="#090A0C" stroke-width="20" stroke-linecap="round" />""")


def icon_audio() -> str:
    shell = _squircle_shell("aud", "#FB7185", "#A78BFA", "#F472B6", glow_cy="50%", glow_opacity=0.28)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="aud-spk" x1="100" y1="154" x2="256" y2="358" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#F5F5F3" />
      <stop offset="100%" stop-color="#C4B5FD" />
    </linearGradient>
    <linearGradient id="aud-wv" x1="274" y1="144" x2="394" y2="368" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#7DD3FC" />
      <stop offset="50%" stop-color="#A78BFA" />
      <stop offset="100%" stop-color="#FB7185" />
    </linearGradient>
  </defs>
  <path d="M104 214 H164 L248 144 C256 138 266 144 266 154 V358 C266 368 256 374 248 368 L164 298 H104 C92 298 84 290 84 278 V234 C84 222 92 214 104 214 Z" fill="url(#aud-spk)" />
  <path d="M300 206 C322 228 322 284 300 306" stroke="url(#aud-wv)" stroke-width="24" stroke-linecap="round" />
  <path d="M340 166 C382 210 382 302 340 346" stroke="url(#aud-wv)" stroke-width="24" stroke-linecap="round" />
  <path d="M380 130 C432 190 432 322 380 382" stroke="url(#aud-wv)" stroke-width="22" stroke-linecap="round" stroke-opacity="0.72" />""")


def icon_wallpapers() -> str:
    shell = _squircle_shell("wal", "#A78BFA", "#38BDF8", "#A78BFA", glow_cy="42%", glow_opacity=0.34)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="wal-sky" x1="256" y1="100" x2="256" y2="412" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#2E1065" />
      <stop offset="58%" stop-color="#1E1B4B" />
      <stop offset="100%" stop-color="#0A0B14" />
    </linearGradient>
    <linearGradient id="wal-m1" x1="88" y1="220" x2="360" y2="412" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#7C3AED" />
      <stop offset="100%" stop-color="#312E81" />
    </linearGradient>
    <linearGradient id="wal-m2" x1="210" y1="240" x2="424" y2="412" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#C4B5FD" />
      <stop offset="100%" stop-color="#4C1D95" />
    </linearGradient>
    <clipPath id="wal-frame">
      <rect x="86" y="102" width="340" height="308" rx="48" />
    </clipPath>
  </defs>
  <g clip-path="url(#wal-frame)">
    <rect x="86" y="102" width="340" height="308" fill="url(#wal-sky)" />
    <circle cx="328" cy="184" r="44" fill="#D4AF6A" />
    <circle cx="328" cy="184" r="56" stroke="#A78BFA" stroke-opacity="0.55" stroke-width="5" />
    <path d="M72 414 L208 214 L344 414 Z" fill="url(#wal-m1)" />
    <path d="M214 414 L322 256 L438 414 Z" fill="url(#wal-m2)" />
  </g>
  <rect x="86" y="102" width="340" height="308" rx="48" stroke="#C4B5FD" stroke-opacity="0.55" stroke-width="5" />""")


def icon_guard() -> str:
    shell = _squircle_shell("grd", "#34D399", "#A78BFA", "#34D399", glow_cy="48%", glow_opacity=0.30)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="grd-shd" x1="128" y1="92" x2="384" y2="416" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#1E293B" />
      <stop offset="100%" stop-color="#0B131E" />
    </linearGradient>
    <linearGradient id="grd-edge" x1="128" y1="92" x2="384" y2="416" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#A78BFA" />
      <stop offset="100%" stop-color="#34D399" />
    </linearGradient>
  </defs>
  <path d="M256 90 L386 140 V248 C386 332 328 386 256 420 C184 386 126 332 126 248 V140 Z" fill="url(#grd-shd)" stroke="url(#grd-edge)" stroke-width="18" stroke-linejoin="round" />
  <rect x="208" y="232" width="96" height="84" rx="22" fill="#F5F5F3" />
  <path d="M226 232 V204 C226 184 239 172 256 172 C273 172 286 184 286 204 V232" stroke="#34D399" stroke-width="20" stroke-linecap="round" />
  <circle cx="256" cy="274" r="14" fill="#0B131E" />""")


def icon_shortcuts() -> str:
    shell = _squircle_shell("key", "#C4B5FD", "#7DD3FC", "#A78BFA", glow_cy="50%", glow_opacity=0.28)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="key-top" x1="112" y1="104" x2="400" y2="380" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#262C47" />
      <stop offset="100%" stop-color="#141829" />
    </linearGradient>
    <linearGradient id="key-sym" x1="176" y1="168" x2="336" y2="328" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#DDD6FE" />
      <stop offset="100%" stop-color="#7DD3FC" />
    </linearGradient>
  </defs>
  <rect x="96" y="102" width="320" height="316" rx="64" fill="#0A0D18" stroke="#A78BFA" stroke-opacity="0.48" stroke-width="5" />
  <rect x="114" y="114" width="284" height="270" rx="52" fill="url(#key-top)" stroke="#FFFFFF" stroke-opacity="0.20" stroke-width="4" />
  <path d="M214 210 V288 M298 210 V288 M214 210 H182 C164 210 152 198 152 180 C152 162 164 150 182 150 C200 150 214 162 214 180 V210 M298 210 H330 C348 210 360 198 360 180 C360 162 348 150 330 150 C312 150 298 162 298 180 V210 M214 288 H182 C164 288 152 300 152 318 C152 336 164 348 182 348 C200 348 214 336 214 318 V288 M298 288 H330 C348 288 360 300 360 318 C360 336 348 348 330 348 C312 348 298 336 298 318 V288 M214 210 H298 M214 288 H298" stroke="url(#key-sym)" stroke-width="24" stroke-linecap="round" stroke-linejoin="round" />""")


def icon_antigravity() -> str:
    shell = _squircle_shell("agy", "#A78BFA", "#38BDF8", "#A78BFA", glow_cy="46%", glow_opacity=0.34)
    return _wrap_svg(f"""{shell}
  <defs>
    <linearGradient id="agy-prism" x1="150" y1="108" x2="362" y2="394" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#F5F5F3" />
      <stop offset="48%" stop-color="#C4B5FD" />
      <stop offset="100%" stop-color="#7DD3FC" />
    </linearGradient>
    <linearGradient id="agy-orbit" x1="94" y1="296" x2="418" y2="196" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#38BDF8" />
      <stop offset="55%" stop-color="#A78BFA" />
      <stop offset="100%" stop-color="#FDE68A" />
    </linearGradient>
  </defs>
  <ellipse cx="256" cy="264" rx="158" ry="56" transform="rotate(-18 256 264)" stroke="url(#agy-orbit)" stroke-width="18" stroke-linecap="round" stroke-opacity="0.72" />
  <path d="M256 104 C266 104 274 111 278 122 L378 364 C384 378 370 390 356 382 L256 322 L156 382 C142 390 128 378 134 364 L234 122 C238 111 246 104 256 104 Z" fill="url(#agy-prism)" />
  <path d="M256 184 L298 296 L256 270 L214 296 Z" fill="#0B0E18" />
  <g transform="translate(256 236)" fill="#FDE68A">
    <path d="M0 -30 L7 -7 L30 0 L7 7 L0 30 L-7 7 L-30 0 L-7 -7 Z" />
  </g>""")


ICONS = {
    "avom-launcher.svg": icon_launcher,
    "avom-browser.svg": icon_browser,
    "avom-files.svg": icon_files,
    "avom-terminal.svg": icon_terminal,
    "avom-control-center.svg": icon_control_center,
    "avom-monitor.svg": icon_monitor,
    "avom-editor.svg": icon_editor,
    "avom-calculator.svg": icon_calculator,
    "avom-audio.svg": icon_audio,
    "avom-wallpapers.svg": icon_wallpapers,
    "avom-guard.svg": icon_guard,
    "avom-shortcuts.svg": icon_shortcuts,
    "avom-antigravity.svg": icon_antigravity,
}


def main() -> int:
    APPS_DIR.mkdir(parents=True, exist_ok=True)
    for filename, builder in ICONS.items():
        dst = APPS_DIR / filename
        dst.write_text(builder(), encoding="utf-8", newline="\n")
    print(f"Generated {len(ICONS)} AVOM Glass-Squircle SVG icons in {APPS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
