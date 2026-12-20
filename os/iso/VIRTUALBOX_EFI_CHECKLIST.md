# Checklist Uji ISO AVOM OS di Oracle VirtualBox EFI

Panduan ini disesuaikan dengan profil **Oracle VirtualBox Manager** milik proyek (`Ubuntu 25.04`, `8192 MB RAM`, `14 vCPU`, `EFI aktif`, `128 MB VMSVGA`).

## 1. Prasyarat Paket ISO di Ubuntu / WSL2
Tool pembuat ISO (`xorriso`, `grub-efi-amd64-bin`, `mtools`) perlu dipasang satu kali jika ingin menjalankan `--mode iso` (mode CI default memakai `--mode stage`):

```bash
sudo apt update && sudo apt install -y xorriso grub-efi-amd64-bin mtools
```

## 2. Membuat Staging Tree & File `.iso`
```bash
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
bash os/iso/build_iso.sh --mode stage --output-dir /tmp/avom-iso-test
# Atau untuk mencetak .iso bootable setelah paket di atas terpasang:
bash os/iso/build_iso.sh --mode iso --output-dir /tmp/avom-iso-test
```

## 3. Pengaturan Wajib di Oracle VirtualBox VM
| Bagian Pengaturan | Nilai Wajib | Alasan Teknis |
| :--- | :--- | :--- |
| **Sistem → Papan Induk** | Centang **Aktifkan EFI (khusus OS)** | `os/iso/grub.cfg` memakai modul `efi_gop` & partisi GPT UEFI |
| **Sistem → Prosesor** | `4`–`14` vCPU, Paravirtualisasi `KVM` | Mendukung simulasi beban CPU paralel & kontainer |
| **Tampilan → Pengendali Grafis** | `VMSVGA` + Memori Video `128 MB` | Sesuai dengan mode *AVOM OS VirtualBox EFI Safe Mode* |
| **Penyimpanan → Optik** | Lampirkan `avom-os-fase4a-efi.iso` | Menyalakan GRUB2 beraksen Continuum Gate × Astral Violet |

## 4. Kriteria Lolos Booting EFI di VirtualBox
1. Menu GRUB2 tampil dengan 3 opsi (`AVOM OS (Fase 4A)`, `AVOM OS Recovery`, dan `AVOM OS VirtualBox EFI Safe Mode`).
2. `avom/SHA256SUMS` di media staging tervalidasi 100% tanpa error.
3. Parameter kernel membawa `lsm=landlock,...` serta subvolume root Btrfs `compress=zstd:1`.
