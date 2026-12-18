# AVOM OS — Cetak Biru Teknis v2.0

**Autonomous Intelligence, Governed by Open-Source Independent Security**  
*Versi 2.0 · Disusun bersama sebagai cetak biru rekayasa praktis*

---

## 1. Identitas, Filosofi, dan Lisensi

### 1.1 Makna Nama (*aevom*) & Arah Merek
- **AVOM** berakar dari **aevom** (ejaan Latin Kuno dari *aevum*, akar Proto-Indo-Eropa `*h₂eyu-`, seakar dengan *aeon* dan *ever*), yang bermakna **era / zaman baru, masa hidup, waktu yang mengalir tanpa putus, dan daya hidup (*vital force*)**.
- **Filosofi Produk:** Sistem operasi yang terasa hidup, responsif tanpa henti, melampaui era komputasi statis—di mana seluruh kemampuan komputer (sistem maupun aplikasi) dapat dikendalikan oleh AI pilihan pengguna, tetapi batas keselamatannya dijaga oleh otoritas keamanan deterministik yang **terpisah, tidak bisa disuap oleh prompt, dan dapat diaudit secara terbuka**.
- **Identitas & Repositori:** Domain diarahkan ke `avom.dev`, `avomos.com`, atau `avom.org`. Repositori resmi proyek: `https://github.com/abdurrahimworkspace/avom`.

### 1.2 Keputusan Lisensi (Pembeda Utama di Pasar)
- **AVOM Guard dan komponen inti OS wajib open-source** (misalnya Apache-2.0 / GPLv2 untuk komponen kernel-space).
- Mengapa ini krusial:
  - **KORA OS** (Kora Systems, basis Linux/Nix) menutup kode mesin inferensi intinya (*Cortex*).
  - **Microsoft Execution Containers** dan **Googlebook** berada dalam ekosistem tertutup vendor besar.
  - Tidak ada pengguna teknis maupun kreator yang rasional akan memberi akses penuh atas perangkatnya kepada "satpam" berjenis *black-box*. Di AVOM, **siapa pun boleh memverifikasi bagaimana AI dikurung**.

---

## 2. Arsitektur 3 Pilar

AVOM v2.0 membagi sistem menjadi **3 pilar utama dengan batas tanggung jawab keras**:

| Pilar | Tanggung Jawab Inti | Basis Teknologi |
| :--- | :--- | :--- |
| **1. AVOM Shell** | Pengalaman desktop cepat, adaptif, dan memukau; pengisolasi jendela AI; gerbang konfirmasi fisik | Wayland Compositor (awal: Hyprland/Niri + Quickshell/AGS), tema deklaratif berbasis prompt AI, *Secure Attention Layer* (`zwlr_layer_shell` + `libinput` hardware-only) |
| **2. AVOM Core** | Orkestrator AI netral-model (lokal + cloud), *intent planner*, manajemen memori model adaptif, karantina *Dual-LLM* | Rust/Python orchestrator, `llama.cpp` / ONNX / NPU lokal, konektor API Claude / GPT / Antigravity / lainnya, `cgroups v2` *auto-unload* |
| **3. AVOM Guard** | Otoritas keamanan independen: *policy engine* deterministik, sandbox kernel, *privacy firewall*, broker GUI/input, *snapshot/rollback*, dan log audit | Rust (nol ketergantungan eksternal pada inti penegak), Linux Landlock LSM, User/Net/PID Namespaces, `PR_SET_NO_NEW_PRIVS`, eBPF, Btrfs/OverlayFS/CAS |

---

## 3. Diagram Arsitektur & Alur Keamanan

### 3.1 Arsitektur Lapisan AVOM v2.0
Menggabungkan orkestrasi AI penuh dengan **Display & Input Broker**, **Hardware-Only Confirmation Gate**, **Dynamic AI Lifecycle**, dan **Snapshot Engine**:

```mermaid
flowchart TD
    User["Pengguna (Keyboard / Mouse / Sentuh Fisik)"] --> Shell["AVOM Shell (Wayland Compositor Adaptif: Floating / Tiling / AI Flow)"]
    Shell -->|"Jalur Langsung (Selalu Aktif)"| Exec["Lapisan Eksekusi (Kernel Linux Tuned + Proton/Wine + Aplikasi)"]
    Shell -->|"Perintah Tujuan / Tema AI"| Core["AVOM Core (Planner + Model Router + Quarantine Dual-LLM)"]
    Core -->|"Permintaan Aksi Terstruktur"| Guard["AVOM Guard (Otoritas Keamanan Independen - Rust)"]

    subgraph GuardBox["AVOM Guard (Tidak Bisa Diubah oleh AI)"]
        Policy["Policy Engine Deterministik (L0-L4 + Taint State)"]
        Confirm["Hardware-Only Gate (Memblokir Input Virtual AI)"]
        Snap["Snapshot & Instant Rollback Engine (Btrfs / CAS)"]
        Audit["Hash-Chained Audit Log (Tamper-Evident)"]
        Sandbox["Kernel Sandbox (Landlock LSM + NetNS + NoNewPrivs + eBPF)"]
        DisplayBroker["Display & Input Broker (Virtual Output + PipeWire DMA-BUF + libei)"]
    end

    Guard --> Policy
    Policy -->|"L3 Butuh Izin"| Confirm
    User -->|"Konfirmasi Fisik (PIN / Klik Nyata)"| Confirm
    Policy -->|"L2/L3 Auto-Snapshot"| Snap
    Policy --> Sandbox
    Policy --> Audit
    Sandbox -->|"Aksi Sistem / File / CLI"| Exec
    DisplayBroker -->|"Aksi GUI (Game / Video Editor)"| Exec
    Core <-->|"cgroups v2 Auto-Unload saat Gaming/Render"| Exec
```

### 3.2 Mesin Status Karantina (*Prompt Injection Defense*)
Label *taint* melekat pada sesi AI secara **monotonik** (sekali tercemar dalam satu sesi, tidak bisa dihapus oleh AI sendiri):

```mermaid
flowchart LR
    Clean["Sesi Bersih (PUBLIC / WORKSPACE)"] -->|"Baca File Rahasia / Env / Key"| Secret["Taint: SECRET"]
    Clean -->|"Baca Web / Email / README Asing"| Untrusted["Taint: UNTRUSTED"]
    Secret -->|"Baca Sumber Asing"| Both["Taint: SECRET + UNTRUSTED"]
    Untrusted -->|"Sentuh Rahasia"| Both

    Secret -->|"Aturan Keras Guard"| RuleSecret["Blokir Total Jaringan Keluar & AI Cloud (Hanya Lokal)"]
    Untrusted -->|"Aturan Keras Guard"| RuleUntrusted["Blokir L3 (Hapus/Sistem) + Blokir Jaringan Keluar"]
    Both -->|"Aturan Keras Guard"| RuleBoth["Isolasi Penuh: Read-Only / Scratch Workspace + Tanpa Jaringan"]
```

---

## 4. Model Keamanan & Ancaman (*AVOM Guard*)

### 4.1 Lima Aturan yang Tidak Boleh Dilanggar
1. **AI tidak pernah menjadi `root` authority.** Semua proses agen berjalan di bawah user non-privilese dengan `PR_SET_NO_NEW_PRIVS` aktif permanen.
2. **AI tidak dapat mengubah kebijakan atau batas izinnya sendiri** (Level L4 dikunci mati untuk agen).
3. **AI tidak dapat membaca, memodifikasi, atau menghapus log audit maupun direktori snapshot** (diblokir di level kernel oleh Landlock LSM).
4. **Input virtual AI tidak pernah boleh menyentuh jendela konfirmasi L3.** Jalur konfirmasi dirender pada *compositor overlay* khusus yang hanya menerima event dari perangkat keras fisik (`libinput` seat filter).
5. **Setiap izin bersifat spesifik, berbatas ruang kerja, berbatas waktu, dan otomatis menghasilkan titik pemulihan sebelum mutasi.**

### 4.2 Matriks Level Tindakan (L0–L4)

| Level | Jenis Tindakan | Kebijakan Guard | Auto-Snapshot | Kondisi Blokir Keras |
| :--- | :--- | :--- | :--- | :--- |
| **L0** | Baca file di workspace terizin, cek status | Otomatis diizinkan | Tidak | Jika di luar allowlist Landlock → `EACCES` |
| **L1** | Buka/tutup aplikasi, atur tata letak jendela | Otomatis diizinkan | Tidak | Akses jaringan tetap mati kecuali diizinkan |
| **L2** | Tulis/ubah file di workspace proyek | Diizinkan dalam sandbox | **Ya (Wajib)** | Ditolak jika minta `--allow-net` saat sesi tainted |
| **L3** | Hapus permanen, ubah sistem, akses luar workspace, pasang paket | **Wajib Konfirmasi Fisik Manusia** | **Ya (Wajib)** | **Diblokir total** jika sesi bertanda `UNTRUSTED` |
| **L4** | Ubah rule Guard, hapus log audit, eskalasi `sudo`/root | **DILARANG PERMANEN** bagi AI | N/A | Selalu ditolak sebelum proses dijalankan |

### 4.3 Pertahanan Berlapis terhadap *Prompt Injection*
Level L0–L4 saja tidak cukup—agen yang diizinkan membaca README asing lalu memanggil API/jaringan tetap bisa membocorkan data. Karena itu Guard menerapkan:
1. **Pemisahan Konteks (*Dual-LLM / Taint*):** Data dari internet, email, atau repositori eksternal menandai sesi sebagai `UNTRUSTED`.
2. **Default Deny Network (`CLONE_NEWUSER | CLONE_NEWNET`):** Setiap eksekusi agen lahir di dalam *network namespace* terisolasi tanpa interface jaringan keluar (hanya `lo` internal), kecuali diizinkan eksplisit pada sesi bersih.
3. **Environment Scrubbing:** Variabel rahasia (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `AWS_*`, `GITHUB_TOKEN`, `SSH_AUTH_SOCK`, serta pola `*SECRET*`, `*TOKEN*`, `*PASSWORD*`) disapu bersih sebelum proses agen dilahirkan.
4. **Tamper-Evident Hash-Chained Audit Log:** Setiap baris di `audit.jsonl` memuat `prev_hash` dan `entry_hash` SHA-256. Mengubah satu karakter di masa lalu akan langsung terdeteksi oleh `avom-guard audit verify`.

---

## 5. Display, Gaming, Kreator & Performa Anti-Ngelag

### 5.1 Display & Input Broker (Solusi Otomatisasi GUI)
Agar AI bisa memainkan game lokal atau mengoperasikan editor video tanpa memakan CPU untuk *screenshot* berulang dan tanpa merebut kursor utama user:
- **Virtual Workspace Output:** Aplikasi dijalankan di layar virtual Wayland tersembunyi atau ruang kerja terisolasi.
- **Zero-Copy Capture:** Pengambilan frame GPU lewat PipeWire + DMA-BUF hanya aktif saat AI benar-benar mengendalikan aplikasi visual (bukan saat tugas CLI/file).
- **Virtual Input Terbatas:** Input injeksi via `libei` / `uinput` hanya terikat ke jendela sandbox target dan otomatis diputus ketika fokus berpindah ke jendela sensitif (browser perbankan, password manager, atau dialog konfirmasi L3).

### 5.2 Dynamic AI Lifecycle (Kencang saat Idle, Nol Lag saat Gaming/Render)
- Model AI lokal 7B–8B mengonsumsi ~5–8 GB RAM/VRAM. Menjalankannya terus-menerus bertentangan dengan janji performa ringan.
- **Solusi:** `AVOM Core` menaruh runtime AI lokal di `cgroup` khusus dengan *idle auto-unload*. Begitu terdeteksi beban *fullscreen game* atau *video rendering*, model berat otomatis dilepas dari memori sehingga **~100% CPU, GPU, dan RAM kembali ke aplikasi pengguna**.

### 5.3 Keterbukaan Soal Kompatibilitas Nyata di Linux
- **Game PC:** Sebagian besar game modern berjalan sangat baik lewat Proton/Wine. Pengecualian nyata adalah game kompetitif dengan *kernel-level anti-cheat* (misalnya Valorant/Vanguard, Fortnite) serta risiko *ban* akun jika AI dipakai di *online multiplayer*—sehingga target otonomi game difokuskan pada game *single-player* dan lokal.
- **Video Editing (CapCut Desktop vs Alternatif):** CapCut Desktop belum memiliki versi Linux native resmi dengan akselerasi GPU penuh. Dukungan kreator di AVOM menargetkan aplikasi native GPU-accelerated (**DaVinci Resolve, Kdenlive, Blender**), **CapCut Web**, atau jembatan VM dengan *GPU passthrough* pada fase lanjutan.
- **Fondasi Performa CachyOS + Stabilitas Immutable:** Mengadopsi optimasi kernel/scheduler (`sched_ext` / BORE), kompilasi `x86-64-v3`, dan `zram`, tetapi dibungkus dalam *atomic/immutable image* (seperti `bootc`/OSTree atau Nix) agar sistem tidak mudah pecah saat pembaruan.

---

## 6. Roadmap Realistis Tim 2 Orang

| Fase | Fokus Utama | Output Konkret & Kriteria Selesai |
| :--- | :--- | :--- |
| **Fase 0 (Sekarang)** | Fondasi arsitektur & bukti keamanan inti | Blueprint v2.0 + **AVOM Guard v0.1** (Rust, zero-dependency, Landlock + NetNS + CAS Rollback + Hash-Chained Audit) lolos 3 skenario uji serang di WSL2/Ubuntu |
| **Fase 1** | Koneksi ke dunia AI nyata | Guard v0.2: eBPF domain allowlist, kebijakan deklaratif per-proyek (`avom.toml`), dan **MCP / Tool Proxy** agar Claude, GPT, Antigravity, & Ollama lokal mengeksekusi alat melalui Guard |
| **Fase 2** | Kendali GUI & Game/Editor terisolasi | Display & Input Broker di Ubuntu 25.04 VM: output Wayland terisolasi + PipeWire + `libei` + prototipe dialog L3 *hardware-only* |
| **Fase 3** | **AVOM Shell** & identitas visual baru | Prototipe desktop adaptif (Hyprland/Niri + Quickshell/AGS) dengan 3 mode instan (*Floating / Tiling / AI Flow*), ubah tema via prompt AI, dan re-desain logo ikonik |
| **Fase 4** | Distribusi OS penuh (*Immutable Image*) | Kernel teroptimasi ala CachyOS + atomic image (`bootc`/Nix) + Btrfs native snapshot + ISO uji VirtualBox & perangkat keras nyata |
