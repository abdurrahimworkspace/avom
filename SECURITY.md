# Kebijakan Keamanan AVOM OS (`SECURITY.md`)

**Autonomous Intelligence, Governed by Open-Source Independent Security.**

## 1. Lima Invarian Keamanan yang Tidak Bisa Dinegosiasikan
1. **AI tidak pernah menjadi `root` authority:** Semua eksekusi agen dibatasi non-root dengan `PR_SET_NO_NEW_PRIVS` permanen dan unit `systemd` `User=avom-agent`.
2. **Kebijakan keamanan tidak boleh diubah AI:** Aksi `L4` diblokir keras sebelum eksekusi; `avom.toml`, `99-avom-performance.conf`, dan `gpu-profiles.toml` divalidasi secara *fail-closed*.
3. **Jejak audit & snapshot tidak tersentuh AI:** `audit.jsonl` (hash-chained SHA-256), `guard-state/snapshots/`, dan subvolume `@avom-snapshots` dikunci di level kernel oleh **Landlock LSM**.
4. **Konfirmasi L3 hanya lewat perangkat keras fisik:** `HardwareOnlyGate` + `FocusGuard` memblokir input virtual AI agar tidak pernah menyetujui jendela eskalasi `L3` atau aplikasi sensitif.
5. **Integritas rilis & OTA kriptografis:** Semua manifest OTA wajib memiliki tanda tangan **Ed25519**, verifikasi SemVer *anti-downgrade*, dan pemulihan atomik Btrfs bila *health check* gagal.

## 2. Verifikasi Tanda Tangan Rilis
```bash
openssl pkeyutl -verify -pubin -inkey avom-release-ed25519.pub \
  -rawin -in manifest.json -sigfile manifest.json.sig
```
- Jangan pernah menerima rilis tanpa tanda tangan detached `.sig` atau memakai kunci privat di dalam repositori publik (`audit_repo_key_hygiene`).

## 3. Pelaporan Kerentanan Keamanan
Laporkan temuan kerentanan secara privat kepada pemelihara proyek melalui:
- GitHub Security Advisories di `https://github.com/abdurrahimworkspace/avom/security`
- Email keamanan: `abdurrahim.workspace@gmail.com`

Sertakan langkah reproduksi, versi commit/tag, dan dampak terhadap boundary Landlock / NetNS / Core / Broker / Release.
