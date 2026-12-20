# `os/` — Fondasi Sistem Operasi AVOM (Fase 4A / Sprint 5)

Direktori ini mengemas seluruh konfigurasi sistem operasi penuh **AVOM OS** di atas prototipe 4 pilar (`guard/`, `proxy/`, `core/`, `broker/`, `shell/`):

- **`Containerfile`** & **`systemd/`**: Definisi *immutable bootable rootfs* berbasis OCI (`fedora-bootc`) lengkap dengan unit `systemd` ber-hardening ketat (`User=avom-agent`, `NoNewPrivileges=yes`, `ProtectSystem=strict`, `CapabilityBoundingSet=`).
- **`kernel/`**: Profil performa responsif ala CachyOS (`99-avom-performance.conf`, `zram-generator.conf` `zstd`, `60-avom-io-scheduler.rules`) beserta auditor *fail-closed* agar parameter keamanan kernel tidak pernah diturunkan.
- **`storage/`**: Skema subvolume **Btrfs** (`@`, `@home`, `@var-log`, `@avom-snapshots`, `@avom-guard-state`) dan *atomic snapshot/rollback engine* yang dilindungi batas kernel `avom-guard`.
- **`iso/`**: Pipeline pembuat ISO UEFI (`grub.cfg` bertema Continuum Gate × Astral Violet, `build_iso.sh`, dan checklist Oracle VirtualBox EFI).

## Uji Cepat (`Terminal 2 · WSL2 Ubuntu`)

```bash
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
bash tests/sprint5_os_demo.sh /home/alim/.local/bin/avom-guard
```
