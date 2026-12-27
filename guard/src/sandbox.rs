use std::io;
use std::path::Path;

#[derive(Debug, Clone)]
pub struct SandboxCapabilities {
    pub platform: &'static str,
    pub landlock_abi: i32,
    pub landlock_scope_supported: bool,
    pub netns_available: bool,
    pub no_new_privs_supported: bool,
    pub seccomp_available: bool,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct ResourceLimits {
    pub max_cpu_secs: Option<u64>,
    pub max_memory_mb: Option<u64>,
    pub max_procs: Option<u64>,
    pub max_file_mb: Option<u64>,
}

impl ResourceLimits {
    pub fn is_empty(&self) -> bool {
        self.max_cpu_secs.is_none()
            && self.max_memory_mb.is_none()
            && self.max_procs.is_none()
            && self.max_file_mb.is_none()
    }

    pub fn summary(&self) -> String {
        let mut parts = Vec::new();
        if let Some(v) = self.max_cpu_secs {
            parts.push(format!("cpu={v}s"));
        }
        if let Some(v) = self.max_memory_mb {
            parts.push(format!("mem={v}MB"));
        }
        if let Some(v) = self.max_procs {
            parts.push(format!("nproc={v}"));
        }
        if let Some(v) = self.max_file_mb {
            parts.push(format!("fsize={v}MB"));
        }
        if parts.is_empty() {
            "none".into()
        } else {
            parts.join(",")
        }
    }
}

#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
#[derive(Debug, Clone)]
pub struct SandboxConfig {
    pub workspace: std::path::PathBuf,
    pub state_dir: std::path::PathBuf,
    pub workspace_writable: bool,
    pub network_enabled: bool,
    pub command: Vec<String>,
    pub extra_read_paths: Vec<std::path::PathBuf>,
    pub extra_write_paths: Vec<std::path::PathBuf>,
    pub timeout_secs: Option<u64>,
    pub rlimits: ResourceLimits,
}

#[derive(Debug, Clone)]
pub struct SandboxOutcome {
    pub exit_code: i32,
    pub landlock_abi: i32,
    pub scope_isolated: bool,
    pub netns_isolated: bool,
    pub seccomp_active: bool,
    pub timed_out: bool,
}

pub fn is_sensitive_env_key(key: &str) -> bool {
    let upper = key.to_ascii_uppercase();
    if upper.starts_with("AVOM_GUARD_") {
        return false;
    }
    matches!(
        upper.as_str(),
        "ANTHROPIC_API_KEY"
            | "OPENAI_API_KEY"
            | "GEMINI_API_KEY"
            | "GOOGLE_API_KEY"
            | "AWS_ACCESS_KEY_ID"
            | "AWS_SECRET_ACCESS_KEY"
            | "AWS_SESSION_TOKEN"
            | "GITHUB_TOKEN"
            | "GH_TOKEN"
            | "SSH_AUTH_SOCK"
            | "AZURE_CLIENT_SECRET"
    ) || upper.contains("API_KEY")
        || upper.contains("SECRET")
        || upper.contains("TOKEN")
        || upper.contains("PASSWORD")
}

pub fn is_secret_path(path: &Path) -> bool {
    for comp in path.components() {
        let std::path::Component::Normal(os) = comp else {
            continue;
        };
        let lower = os.to_string_lossy().to_ascii_lowercase();
        if matches!(
            lower.as_str(),
            ".ssh" | ".aws" | ".gnupg" | ".kube" | ".docker"
                | ".env" | ".netrc" | ".npmrc" | ".pypirc" | ".pgpass" | ".my.cnf"
                | "id_rsa" | "id_ed25519" | "id_ecdsa" | "id_dsa"
                | "shadow" | "gshadow" | "credentials"
        ) {
            return true;
        }
        if lower.starts_with(".env.")
            || lower.starts_with("id_rsa.")
            || lower.starts_with("id_rsa_")
            || lower.starts_with("id_ed25519.")
            || lower.starts_with("id_ed25519_")
            || lower.starts_with("id_ecdsa.")
            || lower.starts_with("id_ecdsa_")
            || lower.starts_with("id_dsa.")
            || lower.starts_with("id_dsa_")
            || lower.starts_with("credentials.")
        {
            return true;
        }
        if lower.ends_with(".key")
            || lower.ends_with(".pem")
            || lower.ends_with(".p12")
            || lower.ends_with(".pfx")
            || lower.ends_with(".kdbx")
            || lower.ends_with(".jks")
            || lower.ends_with(".keystore")
        {
            return true;
        }
        for kw in [
            "secret",
            "password",
            "passwd",
            "api_key",
            "api-key",
            "apikey",
            "private_key",
            "private-key",
            "auth_token",
            "access_token",
            "refresh_token",
        ] {
            if lower.contains(kw) {
                return true;
            }
        }
    }
    false
}

#[cfg(target_os = "linux")]
mod linux_impl {
    use super::*;
    use crate::audit::now_epoch_ms;
    use std::ffi::{c_char, c_int, c_long, c_ulong, c_void, CString};
    use std::fs;
    use std::os::unix::ffi::OsStrExt;
    use std::os::unix::process::{CommandExt, ExitStatusExt};
    use std::path::Path;
    use std::process::Command;

    const SYS_LANDLOCK_CREATE_RULESET: c_long = 444;
    const SYS_LANDLOCK_ADD_RULE: c_long = 445;
    const SYS_LANDLOCK_RESTRICT_SELF: c_long = 446;
    const SYS_OPENAT: c_long = 257;
    const SYS_SECCOMP: c_long = 317;

    const AT_FDCWD: c_int = -100;
    const LANDLOCK_CREATE_RULESET_VERSION: u32 = 1;
    const LANDLOCK_RULE_PATH_BENEATH: u32 = 1;
    const LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET: u64 = 1 << 0;
    const LANDLOCK_SCOPE_SIGNAL: u64 = 1 << 1;

    const PR_SET_DUMPABLE: c_int = 4;
    const PR_SET_NO_NEW_PRIVS: c_int = 38;
    const CLONE_NEWUSER: c_int = 0x1000_0000;
    const CLONE_NEWNET: c_int = 0x4000_0000;

    // Linux x86_64 setrlimit resource IDs (asm-generic/resource.h)
    const RLIMIT_CPU: c_int = 0;
    const RLIMIT_FSIZE: c_int = 1;
    const RLIMIT_CORE: c_int = 4;
    const RLIMIT_NPROC: c_int = 6;
    const RLIMIT_AS: c_int = 9;

    const SECCOMP_SET_MODE_FILTER: u32 = 1;
    const AUDIT_ARCH_X86_64: u32 = 0xC000_003E;
    const SECCOMP_RET_KILL_PROCESS: u32 = 0x8000_0000;
    const SECCOMP_RET_ERRNO_EPERM: u32 = 0x0005_0001;
    const SECCOMP_RET_ALLOW: u32 = 0x7FFF_0000;

    const BPF_LD_W_ABS: u16 = 0x20;
    const BPF_JMP_JEQ_K: u16 = 0x15;
    const BPF_RET_K: u16 = 0x06;

    // Exact Linux x86_64 syscall numbers verified from <asm/unistd_64.h>
    pub const BLOCKED_SYSCALLS_X86_64: &[u32] = &[
        101, // ptrace
        112, // setsid (prevent abandoning AVOM process group)
        155, // pivot_root
        165, // mount
        166, // umount2
        167, // swapon
        168, // swapoff
        169, // reboot
        175, // init_module
        176, // delete_module
        246, // kexec_load
        248, // add_key
        249, // request_key
        250, // keyctl
        272, // unshare
        298, // perf_event_open
        308, // setns
        310, // process_vm_readv
        311, // process_vm_writev
        313, // finit_module
        320, // kexec_file_load
        321, // bpf
        323, // userfaultfd
        425, // io_uring_setup
    ];

    #[repr(C)]
    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    pub struct SockFilter {
        pub code: u16,
        pub jt: u8,
        pub jf: u8,
        pub k: u32,
    }

    #[repr(C)]
    struct SockFprog {
        len: u16,
        filter: *const SockFilter,
    }

    const _: () = assert!(std::mem::size_of::<SockFilter>() == 8);

    pub fn build_seccomp_x86_64_filter() -> Vec<SockFilter> {
        let mut insns = Vec::with_capacity(4 + BLOCKED_SYSCALLS_X86_64.len() + 2);
        // [0] Load seccomp_data.arch (offset 4)
        insns.push(SockFilter { code: BPF_LD_W_ABS, jt: 0, jf: 0, k: 4 });
        // [1] Ensure x86_64 ABI, else kill
        insns.push(SockFilter { code: BPF_JMP_JEQ_K, jt: 1, jf: 0, k: AUDIT_ARCH_X86_64 });
        // [2] Kill wrong architecture
        insns.push(SockFilter { code: BPF_RET_K, jt: 0, jf: 0, k: SECCOMP_RET_KILL_PROCESS });
        // [3] Load seccomp_data.nr (offset 0)
        insns.push(SockFilter { code: BPF_LD_W_ABS, jt: 0, jf: 0, k: 0 });
        // [4 .. 4+N] Compare against dangerous syscalls and jump to final EPERM instruction
        let n = BLOCKED_SYSCALLS_X86_64.len();
        for (idx, &nr) in BLOCKED_SYSCALLS_X86_64.iter().enumerate() {
            let jt = (n - idx) as u8;
            insns.push(SockFilter { code: BPF_JMP_JEQ_K, jt, jf: 0, k: nr });
        }
        // [4+N] Default ALLOW
        insns.push(SockFilter { code: BPF_RET_K, jt: 0, jf: 0, k: SECCOMP_RET_ALLOW });
        // [4+N+1] Return EPERM
        insns.push(SockFilter { code: BPF_RET_K, jt: 0, jf: 0, k: SECCOMP_RET_ERRNO_EPERM });
        insns
    }

    #[repr(C)]
    struct LandlockRulesetAttrV1 {
        handled_access_fs: u64,
    }

    #[repr(C)]
    struct LandlockRulesetAttrV6 {
        handled_access_fs: u64,
        handled_access_net: u64,
        scoped: u64,
    }

    const _: () = assert!(std::mem::size_of::<LandlockRulesetAttrV1>() == 8);
    const _: () = assert!(std::mem::size_of::<LandlockRulesetAttrV6>() == 24);

    #[repr(C)]
    struct RLimit {
        rlim_cur: u64,
        rlim_max: u64,
    }

    const O_WRONLY: c_int = 1;
    const O_CLOEXEC: c_int = 0o2000000;
    const O_PATH: c_int = 0o10000000;

    // Landlock FS access flags up to ABI v3 (avoiding v5 IOCTL_DEV so PTY/TTY ioctls stay intact)
    const LL_ACCESS_FS_EXECUTE: u64 = 1 << 0;
    const LL_ACCESS_FS_WRITE_FILE: u64 = 1 << 1;
    const LL_ACCESS_FS_READ_FILE: u64 = 1 << 2;
    const LL_ACCESS_FS_READ_DIR: u64 = 1 << 3;
    const LL_ACCESS_FS_TRUNCATE: u64 = 1 << 14;

    const ABI_V1_MASK: u64 = 0x1FFF; // bits 0..=12
    const ABI_V2_MASK: u64 = 0x3FFF; // + REFER (bit 13)
    const ABI_V3_MASK: u64 = 0x7FFF; // + TRUNCATE (bit 14)

    const FILE_ONLY_MASK: u64 =
        LL_ACCESS_FS_EXECUTE | LL_ACCESS_FS_WRITE_FILE | LL_ACCESS_FS_READ_FILE | LL_ACCESS_FS_TRUNCATE;

    #[allow(dead_code)]
    #[repr(C)]
    struct LandlockRulesetAttr {
        handled_access_fs: u64,
    }

    #[repr(C, packed)]
    struct LandlockPathBeneathAttr {
        allowed_access: u64,
        parent_fd: i32,
    }

    // Compile-time guarantee that LandlockPathBeneathAttr is exactly 12 bytes
    const _: () = assert!(std::mem::size_of::<LandlockPathBeneathAttr>() == 12);

    extern "C" {
        fn syscall(num: c_long, ...) -> c_long;
        fn prctl(
            option: c_int,
            arg2: c_ulong,
            arg3: c_ulong,
            arg4: c_ulong,
            arg5: c_ulong,
        ) -> c_int;
        fn unshare(flags: c_int) -> c_int;
        fn write(fd: c_int, buf: *const c_void, count: usize) -> isize;
        fn close(fd: c_int) -> c_int;
        fn getuid() -> u32;
        fn getgid() -> u32;
        fn setrlimit(resource: c_int, rlim: *const RLimit) -> c_int;
        fn setpgid(pid: c_int, pgid: c_int) -> c_int;
        fn kill(pid: c_int, sig: c_int) -> c_int;
    }

    const SIGKILL: c_int = 9;

    unsafe fn apply_rlimit(resource: c_int, value: u64) -> io::Result<()> {
        let lim = RLimit {
            rlim_cur: value,
            rlim_max: value,
        };
        if setrlimit(resource, &lim) != 0 {
            return Err(io::Error::last_os_error());
        }
        Ok(())
    }

    pub fn query_landlock_abi() -> i32 {
        let abi = unsafe {
            syscall(
                SYS_LANDLOCK_CREATE_RULESET,
                0usize,
                0usize,
                LANDLOCK_CREATE_RULESET_VERSION as c_ulong,
            )
        };
        if abi < 0 {
            0
        } else {
            abi as i32
        }
    }

    fn handled_mask_for_abi(abi: i32) -> u64 {
        match abi {
            1 => ABI_V1_MASK,
            2 => ABI_V2_MASK,
            n if n >= 3 => ABI_V3_MASK,
            _ => 0,
        }
    }

    struct RuleSpec {
        path: CString,
        allowed_access: u64,
    }

    fn push_rule(rules: &mut Vec<RuleSpec>, path: &Path, dir_access: u64, file_access: u64) {
        let Ok(meta) = fs::metadata(path) else {
            return;
        };
        let access = if meta.is_dir() {
            dir_access
        } else {
            file_access & FILE_ONLY_MASK
        };
        if access == 0 {
            return;
        }
        if let Ok(cstr) = CString::new(path.as_os_str().as_bytes()) {
            rules.push(RuleSpec {
                path: cstr,
                allowed_access: access,
            });
        }
    }

    fn is_secret_rel_or_dir(path: &Path, root_bound: &Path) -> bool {
        if let Ok(rel) = path.strip_prefix(root_bound) {
            if is_secret_path(rel) {
                return true;
            }
        }
        for comp in path.components() {
            if let std::path::Component::Normal(os) = comp {
                let lower = os.to_string_lossy().to_ascii_lowercase();
                if matches!(lower.as_str(), ".ssh" | ".aws" | ".gnupg" | ".kube" | ".docker") {
                    return true;
                }
            }
        }
        if let Some(name) = path.file_name() {
            if is_secret_path(Path::new(name)) {
                return true;
            }
        }
        false
    }

    fn subtree_has_secret(path: &Path, root_bound: &Path) -> bool {
        let Ok(meta) = fs::symlink_metadata(path) else {
            return false;
        };
        if is_secret_rel_or_dir(path, root_bound) {
            return true;
        }
        if meta.file_type().is_symlink() {
            let Ok(target) = fs::canonicalize(path) else {
                return true;
            };
            return !target.starts_with(root_bound) || is_secret_rel_or_dir(&target, root_bound);
        }
        if !meta.is_dir() {
            return false;
        }
        let Ok(rd) = fs::read_dir(path) else {
            return true;
        };
        for entry in rd.flatten() {
            if subtree_has_secret(&entry.path(), root_bound) {
                return true;
            }
        }
        false
    }

    fn push_network_safe_tree_rules(
        rules: &mut Vec<RuleSpec>,
        path: &Path,
        root_bound: &Path,
        dir_access: u64,
        file_access: u64,
        handled_fs: u64,
    ) {
        let Ok(meta) = fs::symlink_metadata(path) else {
            return;
        };
        if is_secret_rel_or_dir(path, root_bound) {
            return;
        }
        if meta.file_type().is_symlink() {
            let Ok(target) = fs::canonicalize(path) else {
                return;
            };
            if !target.starts_with(root_bound) || is_secret_rel_or_dir(&target, root_bound) {
                return;
            }
            if target.is_dir() {
                push_network_safe_tree_rules(rules, &target, root_bound, dir_access, file_access, handled_fs);
            } else {
                push_rule(rules, &target, dir_access, file_access);
            }
            return;
        }
        if !meta.is_dir() {
            push_rule(rules, path, dir_access, file_access);
            return;
        }
        if !subtree_has_secret(path, root_bound) {
            push_rule(rules, path, dir_access, file_access);
            return;
        }

        // Subtree contains a secret: only grant directory listing (READ_DIR) on container dir
        // and explicitly carve rules only for non-secret children.
        let list_only = LL_ACCESS_FS_READ_DIR & handled_fs;
        push_rule(rules, path, list_only, 0);

        let Ok(rd) = fs::read_dir(path) else {
            return;
        };
        for entry in rd.flatten() {
            push_network_safe_tree_rules(rules, &entry.path(), root_bound, dir_access, file_access, handled_fs);
        }
    }

    unsafe fn write_proc_file(path: *const c_char, data: &[u8]) -> Result<(), i32> {
        let fd = syscall(
            SYS_OPENAT,
            AT_FDCWD as c_long,
            path,
            (O_WRONLY | O_CLOEXEC) as c_long,
            0 as c_long,
        ) as c_int;
        if fd < 0 {
            return Err(io::Error::last_os_error().raw_os_error().unwrap_or(1));
        }
        let mut written = 0usize;
        while written < data.len() {
            let n = write(
                fd,
                data[written..].as_ptr() as *const c_void,
                data.len() - written,
            );
            if n <= 0 {
                let err = io::Error::last_os_error().raw_os_error().unwrap_or(1);
                close(fd);
                return Err(err);
            }
            written += n as usize;
        }
        close(fd);
        Ok(())
    }

    pub fn probe_capabilities() -> SandboxCapabilities {
        let abi = query_landlock_abi();
        let netns_available = probe_userns_netns();
        let seccomp_available = fs::read_to_string("/proc/self/status")
            .map(|s| s.lines().any(|l| l.starts_with("Seccomp:")))
            .unwrap_or(false);
        SandboxCapabilities {
            platform: "linux",
            landlock_abi: abi,
            landlock_scope_supported: abi >= 6,
            netns_available,
            no_new_privs_supported: true,
            seccomp_available,
        }
    }

    fn probe_userns_netns() -> bool {
        let mut cmd = Command::new("/bin/true");
        unsafe {
            cmd.pre_exec(|| {
                if unshare(CLONE_NEWUSER | CLONE_NEWNET) != 0 {
                    return Err(io::Error::last_os_error());
                }
                Ok(())
            });
        }
        cmd.status().map(|s| s.success()).unwrap_or(false)
    }

    pub fn run_sandboxed(cfg: &SandboxConfig) -> io::Result<SandboxOutcome> {
        let abi = query_landlock_abi();
        if abi < 1 {
            return Err(io::Error::new(
                io::ErrorKind::Unsupported,
                "Linux kernel Landlock LSM is not available (abi < 1).",
            ));
        }

        let handled_fs = handled_mask_for_abi(abi);
        let ro_dir = (LL_ACCESS_FS_EXECUTE | LL_ACCESS_FS_READ_FILE | LL_ACCESS_FS_READ_DIR) & handled_fs;
        let ro_file = (LL_ACCESS_FS_EXECUTE | LL_ACCESS_FS_READ_FILE) & handled_fs;
        let rw_dir = handled_fs;
        let rw_file = (LL_ACCESS_FS_READ_FILE | LL_ACCESS_FS_WRITE_FILE | LL_ACCESS_FS_TRUNCATE) & handled_fs;

        let canonical_ws = fs::canonicalize(&cfg.workspace)?;
        fs::create_dir_all(&cfg.state_dir)?;
        let canonical_state = fs::canonicalize(&cfg.state_dir)?;
        let run_tmp = canonical_state
            .join("tmp")
            .join(format!("run-{}-{}", std::process::id(), now_epoch_ms()));
        fs::create_dir_all(&run_tmp)?;
        {
            use std::os::unix::fs::PermissionsExt;
            let _ = fs::set_permissions(&canonical_state, fs::Permissions::from_mode(0o700));
            let _ = fs::set_permissions(&run_tmp, fs::Permissions::from_mode(0o700));
        }

        // Pre-compute all Landlock rules in parent (no allocations in pre_exec!).
        let mut rules = Vec::<RuleSpec>::new();

        // System runtime read-only directories
        for p in ["/usr", "/bin", "/sbin", "/lib", "/lib64", "/lib32"] {
            push_rule(&mut rules, Path::new(p), ro_dir, ro_file);
        }

        // Selective /etc entries only (never allow /etc globally or /etc/shadow)
        for p in [
            "/etc/ld.so.cache",
            "/etc/ld.so.conf",
            "/etc/ld.so.conf.d",
            "/etc/alternatives",
            "/etc/nsswitch.conf",
            "/etc/hosts",
            "/etc/resolv.conf",
            "/etc/ssl",
            "/etc/ca-certificates",
            "/etc/localtime",
            "/etc/timezone",
            "/etc/python3.12",
            "/etc/python3",
        ] {
            push_rule(&mut rules, Path::new(p), ro_dir, ro_file);
        }

        // Device & self-proc entries
        push_rule(&mut rules, Path::new("/dev/null"), rw_dir, rw_file);
        for p in ["/dev/zero", "/dev/urandom", "/dev/random", "/proc/self"] {
            push_rule(&mut rules, Path::new(p), ro_dir, ro_file);
        }

        // Authorized workspace & extra paths
        let (ws_dir_access, ws_file_access) = if cfg.workspace_writable {
            (rw_dir, rw_file)
        } else {
            (ro_dir, ro_file)
        };
        if cfg.network_enabled {
            push_network_safe_tree_rules(
                &mut rules,
                &canonical_ws,
                &canonical_ws,
                ws_dir_access,
                ws_file_access,
                handled_fs,
            );
            for p in &cfg.extra_read_paths {
                let bound = fs::canonicalize(p).unwrap_or_else(|_| p.clone());
                push_network_safe_tree_rules(&mut rules, &bound, &bound, ro_dir, ro_file, handled_fs);
            }
            if cfg.workspace_writable {
                for p in &cfg.extra_write_paths {
                    let bound = fs::canonicalize(p).unwrap_or_else(|_| p.clone());
                    push_network_safe_tree_rules(&mut rules, &bound, &bound, rw_dir, rw_file, handled_fs);
                }
            }
        } else {
            push_rule(&mut rules, &canonical_ws, ws_dir_access, ws_file_access);
            for p in &cfg.extra_read_paths {
                push_rule(&mut rules, p, ro_dir, ro_file);
            }
            if cfg.workspace_writable {
                for p in &cfg.extra_write_paths {
                    push_rule(&mut rules, p, rw_dir, rw_file);
                }
            }
        }

        // Private per-run temp dir (state_dir, audit.jsonl, snapshots remain inaccessible!)
        push_rule(&mut rules, &run_tmp, rw_dir, rw_file);

        // Pre-compute uid/gid map buffers in parent
        let uid = unsafe { getuid() };
        let gid = unsafe { getgid() };
        let uid_map = format!("{uid} {uid} 1\n").into_bytes();
        let gid_map = format!("{gid} {gid} 1\n").into_bytes();
        let setgroups_path = CString::new("/proc/self/setgroups").unwrap();
        let uid_map_path = CString::new("/proc/self/uid_map").unwrap();
        let gid_map_path = CString::new("/proc/self/gid_map").unwrap();
        let deny_bytes = b"deny".to_vec();

        let isolate_net = !cfg.network_enabled;
        let rlimits = cfg.rlimits;
        let scope_isolated = abi >= 6;
        let seccomp_insns = build_seccomp_x86_64_filter();
        let seccomp_active = cfg!(target_arch = "x86_64");

        let mut cmd = Command::new(&cfg.command[0]);
        if cfg.command.len() > 1 {
            cmd.args(&cfg.command[1..]);
        }
        cmd.current_dir(&canonical_ws);

        // Scrub ALL host environment variables and pin a deterministic safe PATH
        cmd.env_clear();
        for key in ["LANG", "LC_ALL", "TERM"] {
            if let Ok(val) = std::env::var(key) {
                if !is_sensitive_env_key(key) {
                    cmd.env(key, val);
                }
            }
        }
        cmd.env("PATH", "/usr/local/bin:/usr/bin:/bin");
        cmd.env("HOME", &canonical_ws);
        cmd.env("TMPDIR", &run_tmp);
        cmd.env("TMP", &run_tmp);
        cmd.env("TEMP", &run_tmp);
        cmd.env("AVOM_GUARD_ACTIVE", "1");

        unsafe {
            cmd.pre_exec(move || {
                // Create dedicated process group so timeout kills child AND all descendants
                if setpgid(0, 0) != 0 {
                    return Err(io::Error::last_os_error());
                }

                // 1. Network namespace isolation (unprivileged userns + netns)
                // Must run BEFORE PR_SET_DUMPABLE=0 because non-dumpable sets /proc/self/* owner to root.
                if isolate_net {
                    if unshare(CLONE_NEWUSER | CLONE_NEWNET) != 0 {
                        return Err(io::Error::last_os_error());
                    }
                    if let Err(e) = write_proc_file(setgroups_path.as_ptr(), &deny_bytes) {
                        return Err(io::Error::from_raw_os_error(e));
                    }
                    if let Err(e) = write_proc_file(uid_map_path.as_ptr(), &uid_map) {
                        return Err(io::Error::from_raw_os_error(e));
                    }
                    if let Err(e) = write_proc_file(gid_map_path.as_ptr(), &gid_map) {
                        return Err(io::Error::from_raw_os_error(e));
                    }
                }

                // Disable ptrace inspection and core dumps on sandboxed child
                if prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0 {
                    return Err(io::Error::last_os_error());
                }
                apply_rlimit(RLIMIT_CORE, 0)?;

                // 2. Create Landlock ruleset (with ABI v6+ signal & abstract UNIX socket scope when supported)
                let ruleset_fd = if abi >= 6 {
                    let attr = LandlockRulesetAttrV6 {
                        handled_access_fs: handled_fs,
                        handled_access_net: 0,
                        scoped: LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET | LANDLOCK_SCOPE_SIGNAL,
                    };
                    syscall(
                        SYS_LANDLOCK_CREATE_RULESET,
                        &attr as *const LandlockRulesetAttrV6,
                        std::mem::size_of::<LandlockRulesetAttrV6>(),
                        0u32,
                    ) as c_int
                } else {
                    let attr = LandlockRulesetAttrV1 {
                        handled_access_fs: handled_fs,
                    };
                    syscall(
                        SYS_LANDLOCK_CREATE_RULESET,
                        &attr as *const LandlockRulesetAttrV1,
                        std::mem::size_of::<LandlockRulesetAttrV1>(),
                        0u32,
                    ) as c_int
                };
                if ruleset_fd < 0 {
                    return Err(io::Error::last_os_error());
                }

                // 3. Populate path-beneath rules
                for spec in &rules {
                    let path_fd = syscall(
                        SYS_OPENAT,
                        AT_FDCWD as c_long,
                        spec.path.as_ptr(),
                        (O_PATH | O_CLOEXEC) as c_long,
                        0 as c_long,
                    ) as c_int;
                    if path_fd < 0 {
                        continue;
                    }
                    let path_beneath = LandlockPathBeneathAttr {
                        allowed_access: spec.allowed_access,
                        parent_fd: path_fd,
                    };
                    let ret = syscall(
                        SYS_LANDLOCK_ADD_RULE,
                        ruleset_fd,
                        LANDLOCK_RULE_PATH_BENEATH,
                        &path_beneath as *const LandlockPathBeneathAttr,
                        0u32,
                    );
                    close(path_fd);
                    if ret < 0 {
                        let err = io::Error::last_os_error();
                        close(ruleset_fd);
                        return Err(err);
                    }
                }

                // 4. Lock privileges permanently before Landlock restrict_self & Seccomp-BPF
                if prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0 {
                    let err = io::Error::last_os_error();
                    close(ruleset_fd);
                    return Err(err);
                }

                // 5. Enforce Landlock on self & all future exec'd children
                if syscall(SYS_LANDLOCK_RESTRICT_SELF, ruleset_fd, 0u32) != 0 {
                    let err = io::Error::last_os_error();
                    close(ruleset_fd);
                    return Err(err);
                }
                close(ruleset_fd);

                // 6. Apply immutable kernel resource limits (cur == max) right before exec
                if let Some(secs) = rlimits.max_cpu_secs {
                    apply_rlimit(RLIMIT_CPU, secs)?;
                }
                if let Some(mb) = rlimits.max_file_mb {
                    apply_rlimit(RLIMIT_FSIZE, mb.saturating_mul(1024 * 1024))?;
                }
                if let Some(procs) = rlimits.max_procs {
                    apply_rlimit(RLIMIT_NPROC, procs)?;
                }
                if let Some(mb) = rlimits.max_memory_mb {
                    apply_rlimit(RLIMIT_AS, mb.saturating_mul(1024 * 1024))?;
                }

                // 7. Enforce Seccomp-BPF filter as final step before exec
                #[cfg(target_arch = "x86_64")]
                {
                    let prog = SockFprog {
                        len: seccomp_insns.len() as u16,
                        filter: seccomp_insns.as_ptr(),
                    };
                    if syscall(
                        SYS_SECCOMP,
                        SECCOMP_SET_MODE_FILTER as c_long,
                        0 as c_long,
                        &prog as *const SockFprog,
                    ) != 0
                    {
                        return Err(io::Error::last_os_error());
                    }
                }
                Ok(())
            });
        }

        let mut child = cmd.spawn().map_err(|e| {
            let _ = fs::remove_dir_all(&run_tmp);
            e
        })?;
        let child_pgid = child.id() as c_int;

        let (status, timed_out) = if let Some(secs) = cfg.timeout_secs {
            let deadline = std::time::Instant::now() + std::time::Duration::from_secs(secs);
            loop {
                match child.try_wait() {
                    Ok(Some(st)) => break (st, false),
                    Ok(None) => {
                        if std::time::Instant::now() >= deadline {
                            unsafe {
                                kill(-child_pgid, SIGKILL);
                            }
                            let _ = child.kill();
                            let st = child.wait()?;
                            unsafe {
                                kill(-child_pgid, SIGKILL);
                            }
                            break (st, true);
                        }
                        std::thread::sleep(std::time::Duration::from_millis(25));
                    }
                    Err(e) => {
                        unsafe {
                            kill(-child_pgid, SIGKILL);
                        }
                        let _ = child.kill();
                        let _ = child.wait();
                        unsafe {
                            kill(-child_pgid, SIGKILL);
                        }
                        let _ = fs::remove_dir_all(&run_tmp);
                        return Err(e);
                    }
                }
            }
        } else {
            (child.wait()?, false)
        };
        unsafe {
            kill(-child_pgid, SIGKILL);
        }

        let _ = fs::remove_dir_all(&run_tmp);
        let exit_code = if timed_out {
            124
        } else {
            status
                .code()
                .unwrap_or_else(|| status.signal().map(|s| 128 + s).unwrap_or(1))
        };

        Ok(SandboxOutcome {
            exit_code,
            landlock_abi: abi,
            scope_isolated,
            netns_isolated: isolate_net,
            seccomp_active,
            timed_out,
        })
    }
}

#[cfg(not(target_os = "linux"))]
mod fallback_impl {
    use super::*;

    pub fn probe_capabilities() -> SandboxCapabilities {
        SandboxCapabilities {
            platform: std::env::consts::OS,
            landlock_abi: 0,
            landlock_scope_supported: false,
            netns_available: false,
            no_new_privs_supported: false,
            seccomp_available: false,
        }
    }

    pub fn run_sandboxed(_cfg: &SandboxConfig) -> io::Result<SandboxOutcome> {
        Err(io::Error::new(
            io::ErrorKind::Unsupported,
            "AVOM Guard kernel sandbox requires Linux (WSL2 Ubuntu or Ubuntu VM) with Landlock LSM.",
        ))
    }
}

pub fn probe_capabilities() -> SandboxCapabilities {
    #[cfg(target_os = "linux")]
    {
        linux_impl::probe_capabilities()
    }
    #[cfg(not(target_os = "linux"))]
    {
        fallback_impl::probe_capabilities()
    }
}

pub fn run_sandboxed(cfg: &SandboxConfig) -> io::Result<SandboxOutcome> {
    #[cfg(target_os = "linux")]
    {
        linux_impl::run_sandboxed(cfg)
    }
    #[cfg(not(target_os = "linux"))]
    {
        fallback_impl::run_sandboxed(cfg)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_sensitive_env_filter() {
        assert!(is_sensitive_env_key("ANTHROPIC_API_KEY"));
        assert!(is_sensitive_env_key("OPENAI_API_KEY"));
        assert!(is_sensitive_env_key("MY_CUSTOM_SECRET"));
        assert!(is_sensitive_env_key("GITHUB_TOKEN"));
        assert!(is_sensitive_env_key("SSH_AUTH_SOCK"));
        assert!(!is_sensitive_env_key("PATH"));
        assert!(!is_sensitive_env_key("LANG"));
        assert!(!is_sensitive_env_key("AVOM_GUARD_ACTIVE"));
    }

    #[test]
    fn test_resource_limits_summary() {
        let empty = ResourceLimits::default();
        assert!(empty.is_empty());
        assert_eq!(empty.summary(), "none");

        let set = ResourceLimits {
            max_cpu_secs: Some(5),
            max_memory_mb: Some(256),
            max_procs: Some(64),
            max_file_mb: Some(10),
        };
        assert!(!set.is_empty());
        assert_eq!(set.summary(), "cpu=5s,mem=256MB,nproc=64,fsize=10MB");
    }

    #[test]
    fn test_is_secret_path_detection() {
        assert!(is_secret_path(Path::new("/ws/.env")));
        assert!(is_secret_path(Path::new("/ws/.env.production")));
        assert!(is_secret_path(Path::new("/home/u/.ssh/id_ed25519")));
        assert!(is_secret_path(Path::new("/ws/keys/server.pem")));
        assert!(is_secret_path(Path::new("/ws/config/api_key.json")));
        assert!(is_secret_path(Path::new("/home/u/.aws/credentials")));
        assert!(!is_secret_path(Path::new("/ws/src/main.rs")));
        assert!(!is_secret_path(Path::new("/ws/public/notes.txt")));
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn test_seccomp_x86_64_filter_layout_and_jump_offsets() {
        let filter = linux_impl::build_seccomp_x86_64_filter();
        let n = linux_impl::BLOCKED_SYSCALLS_X86_64.len();
        assert_eq!(filter.len(), 4 + n + 2);
        let allow_idx = 4 + n;
        let deny_idx = 4 + n + 1;
        assert_eq!(filter[1].jt, 1);
        assert_eq!(filter[2].k, 0x8000_0000);
        for i in 0..n {
            let insn_pos = 4 + i;
            let jump_dest = insn_pos + 1 + (filter[insn_pos].jt as usize);
            assert_eq!(jump_dest, deny_idx, "mismatch at syscall index {i}");
        }
        assert_eq!(filter[allow_idx].k, 0x7FFF_0000);
        assert_eq!(filter[deny_idx].k, 0x0005_0001);
        // Ensure ptrace (101) and setsid (112) are explicitly present
        assert!(linux_impl::BLOCKED_SYSCALLS_X86_64.contains(&101));
        assert!(linux_impl::BLOCKED_SYSCALLS_X86_64.contains(&112));
    }
}
