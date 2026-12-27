# AVOM OS Arch Linux Live Desktop ISO (`archiso` `releng`) — GUI v1.0

Profil ini membangun **Live Desktop Showcase ISO** berbasis profil resmi [`releng`](https://wiki.archlinux.org/title/Archiso) Arch Linux dengan **AVOM OS GUI v1.0** yang terinspirasi oleh **CachyOS + Hyprland**: cepat, ringan, modular, dapat dikustomisasi penuh secara live, serta terikat ke identitas **Continuum Gate (`Astral Violet #A78BFA` × `Obsidian #0A0B12`)** dan penjaga keamanan **AVOM Guard** (`avom-guard`, `/etc/avom/avom.toml`, dan `avom-mcp`).

## Komponen Antarmuka (AVOM Shell v1.0)
- **Compositor:** Hyprland (`0.57.2-5`, konfigurasi Lua native `~/.config/hypr/hyprland.lua`) — efek *blur* dan bayangan aktif otomatis di GPU bare-metal dan otomatis ringan di VM agar bebas lag.
- **Top Bar:** Floating Pill Islands **Waybar** (Workspace dots -> pil aktif Astral Violet, tanggal/jam di tengah, pil live **`GUARD L2 | ABI 11 | NET OFF`**, CPU/RAM, Audio, tombol Control Center & Power Menu).
- **Bottom Dock:** Floating Glass **nwg-dock-hyprland** dengan ikon Papirus Dark (`Chromium`, `Thunar`, `Terminal`, `AVOM Control Center`, `System Monitor btop`, `Mousepad`, `Galculator`, `Pavucontrol`).
- **Control Center & Notifikasi:** **SwayNC** panel kanan (DND, volume, MPRIS media, grid tombol cepat) + **AVOM Control Center (`GTK4 / Libadwaita`)** untuk Overview hardware, kustomisasi tema **7 preset resmi / warna hex bebas / Prompt-to-Theme anti-injeksi**, pengaturan *corner radius* & *gaps*, galeri wallpaper, status AVOM Guard, serta peluncur aplikasi.
- **Launcher, Lockscreen, Terminal & Monitoring:** **Rofi Spotlight** (`SUPER + D`), **Hyprpaper v0.8+** (`4 wallpaper 1080p orisinal` + `SUPER + W`, via `avom-wallpaper-daemon.sh` yang memakai `swaybg` `wl_shm` di VirtualBox `vmwgfx` dan `hyprpaper` native di GPU bare-metal), **Hyprlock** (`SUPER + L`), **Kitty** + **Fastfetch** + **Btop** bertema Astral Violet.

## Aplikasi Bawaan Default
- **Browser Web:** **Chromium** (`avom-browser.sh`, otomatis memakai Wayland Ozone + fallback SwiftShader hanya di VirtualBox `vmwgfx`).
- **File Manager & Utilitas:** **Thunar** (+ dukungan arsip `file-roller`), **Mousepad**, **Galculator**, **imv** (penampil gambar), **mpv** (pemutar media), **btop**, **fastfetch**, **grim** + **slurp** + **wl-clipboard**.
- **Sistem & Jaringan:** **NetworkManager** + `nm-connection-editor`, **Blueman**, **PipeWire / WirePlumber**, dan **Pavucontrol**.

## Keamanan, Memori & Performa Terintegrasi
- **AVOM Guard Kernel Sandbox:** Landlock (termasuk ABI v6+ signal & abstract UNIX socket scope), x86_64 **Seccomp-BPF** (blokir `ptrace`, `setsid`, `bpf`, `io_uring_setup`, `userfaultfd`, dll.), `PR_SET_DUMPABLE=0`, `RLIMIT_CORE=0`, CLI ceiling enforcement terhadap `/etc/avom/avom.toml`, audit hash-chain ber-`flock` (`0700`/`0600`), dan isolasi aturan abaikan snapshot ke `state_dir`.
- **Memori ala macOS & Performa ala CachyOS (`avom-perf`):** Swap terkompresi **ZRAM `zstd`** (`vm.swappiness=180`), **`earlyoom`** menjaga UI & guard tetap hidup saat beban puncak, **TCP BBR + FQ**, aturan I/O scheduler NVMe/SSD/HDD, journald terbatas (`128M`/`64M`), `avom-ai.slice`, dan `scx-scheds` siap pakai.
- **Firewall & Pentest Modular (`avom-pentest`):** Firewall bawaan **nftables** *default-deny inbound* (`sshd.service` dimask), paket audit inti (`nmap`, `tcpdump`, `nc`, `socat`, `whois`, `dig`, `mtr`, `strace`, `ltrace`, `lynis`), dan cakupan otorisasi `/etc/avom/pentest-scope.toml`.
- **Desktop Automation Bridge (`avom-desktop-ctl` + `SUPER+ESC`):** Kontrol aplikasi Wayland via **Hyprland IPC + `wtype` + `grim`** yang dijaga **FocusGuard**, blokir anti-cheat kompetitif/eskalasi, dan **Physical Kill-Switch (`SUPER+ESC`)**.

## Catatan Pengujian Dual Hypervisor (QEMU/KVM vs VirtualBox)
- **QEMU/KVM (`-enable-kvm -cpu host -m 4096 -smp 4`, OVMF UEFI, `-vga std`):** Referensi baseline Linux KVM.
- **VirtualBox 7.2 di Windows 11 NEM/WHPX (`VMSVGA`, `3D ON`, VRAM `128 MB`, RAM `4096 MB`, UEFI):** Gunakan `--paravirtprovider default --cpus 2 --apic on --x86-x2apic on --ioapic on` (KVM paravirt default agar Linux 7.3+ bebas spinlock `udev`). Pada `vmwgfx` (`SVGA3D`), `avom-kitty.sh` (`LIBGL_ALWAYS_SOFTWARE=1`), `avom-wallpaper-daemon.sh` (`swaybg`), `.bash_profile` (`GSK_RENDERER=cairo`), dan `avom-browser.sh` (`swiftshader`) menjaga seluruh klien OpenGL/GTK4/Wayland stabil tanpa memengaruhi performa GPU bare-metal.

## Cara Build (Docker `archlinux:latest`)
```bash
python os/archiso/generate_wallpapers.py
docker run --rm --privileged \
  -v /path/to/avom:/repo \
  -v /path/to/avom/dist:/out \
  -v avom-arch-pkg-cache:/var/cache/pacman/pkg \
  archlinux:latest \
  bash /repo/os/archiso/build_arch_iso.sh
```
