# `os/` — Fondasi Sistem Operasi AVOM (Fase 4A & 4B / Sprint 5–6)

Direktori ini mengemas fondasi sistem operasi penuh **AVOM OS** di atas 4 pilar userspace (`guard/`, `proxy/`, `core/`, `broker/`, `shell/`):

- **`Containerfile`** & **`systemd/`**: Definisi *immutable bootable rootfs* berbasis OCI (`fedora-bootc`) lengkap dengan unit `systemd` ber-hardening ketat (`User=avom-agent`, `NoNewPrivileges=yes`, `ProtectSystem=strict`, `CapabilityBoundingSet=`).
- **`kernel/`**: Profil performa responsif ala CachyOS (`99-avom-performance.conf`, `zram-generator.conf` `zstd`, `60-avom-io-scheduler.rules`) beserta auditor *fail-closed* agar parameter keamanan kernel tidak pernah diturunkan.
- **`storage/`**: Skema subvolume **Btrfs** (`@`, `@home`, `@var-log`, `@avom-snapshots`, `@avom-guard-state`) dan *atomic snapshot/rollback engine* yang dilindungi batas kernel `avom-guard`.
- **`iso/`**: Pipeline pembuat ISO UEFI (`grub.cfg` bertema Continuum Gate × Astral Violet, `build_iso.sh`, dan checklist Oracle VirtualBox EFI).
- **`compat/`**: Sandbox kompatibilitas game single-player (**Proton/Wine/DXVK**) & aplikasi kreator (**Kdenlive**, **DaVinci Resolve**, **CapCut Web**) dengan blokir AI pada *kernel anti-cheat* dan handoff `LifecyclePolicy` Anti-Lag.
- **`drivers/`**: Matriks profil driver GPU/DRM/KMS & Wayland (`amd_radv`, `intel_anv`, `nvidia_open`, `virtualbox_vmsvga`, `virtio_virgl`, `software_fallback`).

## Uji Cepat (`Terminal 2 · WSL2 Ubuntu`)

```bash
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
bash tests/sprint5_os_demo.sh /home/alim/.local/bin/avom-guard
bash tests/sprint6_compat_redteam_demo.sh /home/alim/.local/bin/avom-guard
```
