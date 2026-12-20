# AVOM Shell v0.1 (`shell/`)

Antarmuka desktop adaptif & mesin tema deklaratif **AVOM OS** (Sprint 4 · Epic `AVOM-4`) dengan branding resmi **Continuum Gate (`Varian A Architectural` × `Astral Violet #A78BFA`)** dan dukungan penuh warna kustom bebas dari user.

## Komponen Utama
- **`theme.py` (`AVOM-45`):** *ThemeEngine* berbasis W3C tokens (`design/brand/avom-tokens.tokens.json`), validasi hex ketat `#RRGGBB` + kontras WCAG, preset resmi (`astral-violet` default), dan **custom hex bebas** + generator CSS/Hyprland & SVG logo dinamis.
- **`layout.py` & `topbar.py` (`AVOM-48`):** `LayoutModeController` dengan 3 mode instan (**Floating**, **Tiling**, **AI Flow**) bebas tumpang tindih, serta *Top Bar* + renderer desktop SVG (`1280×720`) memakai ikon **Varian C Micro**.
- **`prompt_theme.py` (`AVOM-51`):** `PromptThemeTranslator` penerjemah prompt bahasa alami (kata kunci/hex) menjadi tema aman—menolak injeksi shell/prompt secara fail-closed.

## Uji Cepat (`WSL2 Ubuntu`)
```bash
export PYTHONPATH="$PWD/shell"
python3 -m unittest discover -s shell/tests -v
python3 -m avom_shell theme show
python3 -m avom_shell theme custom --accent "#10B981" --surface "#08120E"
python3 -m avom_shell layout-demo --mode ai_flow
python3 -m avom_shell prototype-demo --guard-bin /home/alim/.local/bin/avom-guard
```
