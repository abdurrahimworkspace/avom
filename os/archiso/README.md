# AVOM OS Arch Linux Live Desktop ISO (`archiso` `releng`)

Profil ini membangun **Live Desktop Showcase ISO** berbasis profil resmi [`releng`](https://wiki.archlinux.org/title/Archiso) Arch Linux dengan desktop **Wayland Hyprland**, top bar **Waybar** (+ indikator langsung **AVOM Guard**), notifikasi **Mako**, terminal **Kitty**, launcher **Wofi**, serta **AVOM Guard** (`avom-guard` terpasang di `/usr/local/bin/avom-guard` dengan kebijakan bawaan `/etc/avom/avom.toml`) dan jembatan MCP `/opt/avom` (`/usr/local/bin/avom-mcp`).

## Keputusan Arsitektur (Design Rationale)
1. **Native `hyprland.lua` (terverifikasi empiris di Hyprland `0.57.2-5`):** Di Arch Linux modern (`hyprland 0.57.2-5`), Hyprland menggunakan `Config::Lua::CConfigManager` dan secara native membaca `~/.config/hypr/hyprland.lua`. Menggunakan `hyprland.lua` bukan workaround, melainkan konfigurasi native upstream.
2. **Kompatibilitas VirtualBox 3D (`avom-kitty.sh` + `scale = 1`):**
   - VirtualBox `VMSVGA` melaporkan ukuran fisik EDID `0x0 mm`, sehingga `scale = "auto"` memicu `scale: 2` (desktop zoom). `hyprland.lua` menetapkan `scale = 1` eksplisit.
   - Driver kernel `vmwgfx` / `SVGA3D` mengalami kegagalan impor DMABUF (`wl_surface.attach` error) pada klien OpenGL/GLFW seperti Kitty; `avom-kitty.sh` secara otomatis menyalakan `LIBGL_ALWAYS_SOFTWARE=1` hanya jika `DRIVER=vmwgfx` terdeteksi, sementara compositor Hyprland tetap memakai `SVGA3D` 3D dan GPU bare-metal tetap 100% akselerasi hardware.
3. **Komplemen terhadap OS Immutable `bootc`:** Profil `archiso releng` ini dipakai sebagai **Live Desktop Showcase ISO** (UEFI, hostname `avom-os`, autologin user non-root `avom` tanpa `wheel`/`sudo`), sementara rilis sistem terinstal AVOM OS tetap mempertahankan arsitektur **immutable `bootc` (`os/Containerfile`) + subvolume Btrfs atomik + rollback & OTA** agar AI agen tidak dapat merusak root filesystem host.
4. **Tema Astral Violet & Kelengkapan Desktop:** Seluruh komponen UI (Hyprland borders/background, Waybar + `custom/guard` pill, Mako, Kitty, Wofi, `.desktop` launchers) memakai aksen **Astral Violet `#A78BFA`** di atas latar **Obsidian `#0A0B12`**, plus `wl-clipboard`, `grim`, `slurp`, dan `xdg-desktop-portal-gtk`.
5. **Kompresi `zstd` SquashFS:** `airootfs_image_tool_options` memakai `zstd` level 3 agar build ISO dan dekompresi live boot berjalan cepat.

## Catatan Pengujian Dual Hypervisor (QEMU/KVM vs VirtualBox)
- **QEMU/KVM (`-enable-kvm -cpu host -m 4096 -smp 4`, OVMF UEFI, `-vga std`):** Referensi baseline Linux KVM untuk memvalidasi boot UEFI, Hyprland, Waybar, Mako, Kitty, Wofi, `avom-guard`, dan `avom-mcp`.
- **VirtualBox 7.2 di Windows 11 NEM/WHPX (`VMSVGA`, `3D ON`, VRAM `128 MB`, RAM `4096 MB`, UEFI):** Pada Windows host dengan Hyper-V/Core Isolation aktif, VirtualBox berjalan di atas backend NEM/WHPX; gunakan `--paravirtprovider hyperv --cpus 2` dengan `--apic on` (guest x86_64 UEFI wajib APIC aktif) untuk menghindari panic `ENTRY_TRAMPOLINE` pada kernel `linux` modern di atas NEM.

## Cara Build (Docker `archlinux:latest`)
```bash
docker run --rm --privileged \
  -v /path/to/avom:/repo \
  -v /path/to/avom/dist:/out \
  -v avom-arch-pkg-cache:/var/cache/pacman/pkg \
  archlinux:latest \
  bash /repo/os/archiso/build_arch_iso.sh
```
