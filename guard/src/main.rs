mod audit;
mod config;
mod policy;
mod sandbox;
mod sha256;
mod snapshot;

use audit::{append_entry, append_entry_with_preverified, list_entries, verify_chain, AuditEntryInput};
use config::{
    load_config, validate_config_outside_workspace, validate_workspace_state_isolation,
    MAX_CPU_SECS, MAX_FILE_MB, MAX_MEMORY_MB, MAX_PROCS, MAX_TIMEOUT_SECS, MIN_MEMORY_MB,
};
use policy::{evaluate_policy, ActionLevel, PolicyRequest, TaintFlag};
use sandbox::{probe_capabilities, run_sandboxed, ResourceLimits, SandboxConfig};
use snapshot::{create_snapshot, list_snapshots, rollback_snapshot};
use std::fs;
use std::path::{Path, PathBuf};
use std::process;

fn print_help() {
    println!(
        "\
AVOM Guard v0.1 — Deterministic AI Security Enforcer
Open-source independent boundary for AI-native computing

USAGE:
  avom-guard init --workspace <dir> --state-dir <dir>
  avom-guard status [--state-dir <dir>] [--config <path>]
  avom-guard config validate --config <path> --state-dir <dir>
  avom-guard run --workspace <dir> --state-dir <dir> [--level <L0|L1|L2|L3|L4>]
                   [--config <path>] [--timeout <secs>]
                   [--max-cpu <secs>] [--max-memory-mb <mb>] [--max-procs <n>] [--max-file-mb <mb>]
                   [--allow-net] [--taint <untrusted|secret>]... [--confirm-human]
                   -- <command> [args...]
  avom-guard snapshot create --workspace <dir> --state-dir <dir> [--label <name>]
  avom-guard snapshot list --state-dir <dir>
  avom-guard rollback --workspace <dir> --state-dir <dir> [--id <snap_id> | --latest]
  avom-guard audit list --state-dir <dir> [--limit <n>]
  avom-guard audit verify --state-dir <dir>
"
    );
}

fn require_val(args: &[String], i: &mut usize, flag: &str) -> Result<String, String> {
    if *i + 1 >= args.len() {
        return Err(format!("Missing value for {flag}"));
    }
    *i += 1;
    Ok(args[*i].clone())
}

fn canonical_or_raw(p: &Path) -> String {
    fs::canonicalize(p)
        .unwrap_or_else(|_| p.to_path_buf())
        .to_string_lossy()
        .to_string()
}

fn cmd_init(args: &[String]) -> Result<i32, String> {
    let mut workspace: Option<PathBuf> = None;
    let mut state_dir: Option<PathBuf> = None;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--workspace" => workspace = Some(PathBuf::from(require_val(args, &mut i, "--workspace")?)),
            "--state-dir" => state_dir = Some(PathBuf::from(require_val(args, &mut i, "--state-dir")?)),
            other => return Err(format!("Unknown flag '{other}' for init")),
        }
        i += 1;
    }
    let ws = workspace.ok_or("Missing --workspace")?;
    let state = state_dir.ok_or("Missing --state-dir")?;
    validate_workspace_state_isolation(&ws, &state)?;
    fs::create_dir_all(&ws).map_err(|e| format!("Failed creating workspace: {e}"))?;
    fs::create_dir_all(&state).map_err(|e| format!("Failed creating state-dir: {e}"))?;

    let pre = verify_chain(&state).map_err(|e| format!("Audit check failed: {e}"))?;
    if !pre.valid {
        return Err(format!("Existing audit tampering detected before init: {}", pre.message));
    }

    let snap = create_snapshot(&ws, &state, "init-baseline")
        .map_err(|e| format!("Baseline snapshot failed: {e}"))?;
    let entry = append_entry_with_preverified(
        &state,
        AuditEntryInput {
            action: "init".into(),
            level: "L0".into(),
            taints: vec![],
            decision: "ALLOW".into(),
            reason: "Initialized AVOM Guard workspace and baseline snapshot.".into(),
            workspace: canonical_or_raw(&ws),
            command: vec!["avom-guard".into(), "init".into()],
            snapshot_id: Some(snap.id.clone()),
            exit_code: Some(0),
        },
        true,
    )
    .map_err(|e| format!("Audit write failed: {e}"))?;

    println!("[AVOM Guard] Initialized");
    println!("  workspace : {}", canonical_or_raw(&ws));
    println!("  state_dir : {}", canonical_or_raw(&state));
    println!("  snapshot  : {} ({} files)", snap.id, snap.file_count);
    println!("  audit_seq : #{} ({})", entry.seq, &entry.entry_hash[..16]);
    Ok(0)
}

fn cmd_status(args: &[String]) -> Result<i32, String> {
    let mut state_dir: Option<PathBuf> = None;
    let mut config_path: Option<PathBuf> = None;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--state-dir" => state_dir = Some(PathBuf::from(require_val(args, &mut i, "--state-dir")?)),
            "--config" => config_path = Some(PathBuf::from(require_val(args, &mut i, "--config")?)),
            other => return Err(format!("Unknown flag '{other}' for status")),
        }
        i += 1;
    }

    let caps = probe_capabilities();
    println!("[AVOM Guard v0.1 Status]");
    println!("  platform       : {}", caps.platform);
    println!("  landlock_abi   : {}", caps.landlock_abi);
    println!(
        "  landlock_scope : {}",
        if caps.landlock_scope_supported {
            "OK (ABI >= 6)"
        } else {
            "UNAVAILABLE"
        }
    );
    println!(
        "  userns_netns   : {}",
        if caps.netns_available { "OK" } else { "UNAVAILABLE" }
    );
    println!(
        "  no_new_privs   : {}",
        if caps.no_new_privs_supported { "OK" } else { "UNAVAILABLE" }
    );
    println!(
        "  seccomp_bpf    : {}",
        if caps.seccomp_available { "OK" } else { "UNAVAILABLE" }
    );

    if let Some(state) = state_dir {
        let snaps = list_snapshots(&state).map_err(|e| format!("Failed listing snapshots: {e}"))?;
        let verify = verify_chain(&state).map_err(|e| format!("Failed verifying audit: {e}"))?;
        let (cfg_status, policy_summary) = match load_config(config_path.as_deref(), &state) {
            Ok(Some((p, c))) => (
                canonical_or_raw(&p),
                Some(format!(
                    "max_level={} allow_net={}",
                    c.effective_max_level(),
                    c.allow_net
                )),
            ),
            Ok(None) => (
                "none".to_string(),
                Some("max_level=L1 allow_net=false (fail-closed default)".to_string()),
            ),
            Err(e) => (format!("INVALID ({e})"), None),
        };
        println!("  state_dir      : {}", canonical_or_raw(&state));
        println!("  config         : {cfg_status}");
        if let Some(pol) = policy_summary {
            println!("  policy         : {pol}");
        }
        println!("  snapshots      : {}", snaps.len());
        println!(
            "  audit_chain    : {} ({} entries)",
            if verify.valid { "VALID" } else { "TAMPERED" },
            verify.total_entries
        );
    } else if let Some(cfg_file) = config_path {
        let dummy_state = PathBuf::from("/nonexistent-avom-status-check");
        let (cfg_status, policy_summary) = match load_config(Some(&cfg_file), &dummy_state) {
            Ok(Some((p, c))) => (
                canonical_or_raw(&p),
                Some(format!(
                    "max_level={} allow_net={}",
                    c.effective_max_level(),
                    c.allow_net
                )),
            ),
            Ok(None) => ("none".to_string(), None),
            Err(e) => (format!("INVALID ({e})"), None),
        };
        println!("  config         : {cfg_status}");
        if let Some(pol) = policy_summary {
            println!("  policy         : {pol}");
        }
    }
    Ok(0)
}

fn enforce_ceiling(
    name: &str,
    cli: Option<u64>,
    cfg: Option<u64>,
) -> Result<Option<u64>, String> {
    if let (Some(c), Some(limit)) = (cli, cfg) {
        if c > limit {
            return Err(format!(
                "Requested {name} ({c}) exceeds human-configured avom.toml ceiling ({limit})."
            ));
        }
    }
    Ok(cli.or(cfg))
}

fn parse_bounded_u64(flag: &str, val: &str, min: u64, max: u64) -> Result<u64, String> {
    let n: u64 = val.parse().map_err(|_| format!("Invalid {flag} '{val}'"))?;
    if n < min || n > max {
        return Err(format!("{flag} must be between {min} and {max}."));
    }
    Ok(n)
}

fn cmd_run(args: &[String]) -> Result<i32, String> {
    let mut workspace: Option<PathBuf> = None;
    let mut state_dir: Option<PathBuf> = None;
    let mut config_path: Option<PathBuf> = None;
    let mut level: Option<ActionLevel> = None;
    let mut cli_timeout: Option<u64> = None;
    let mut cli_cpu: Option<u64> = None;
    let mut cli_mem_mb: Option<u64> = None;
    let mut cli_procs: Option<u64> = None;
    let mut cli_file_mb: Option<u64> = None;
    let mut allow_net = false;
    let mut taints = Vec::<TaintFlag>::new();
    let mut human_approved = false;
    let mut command = Vec::<String>::new();

    let mut i = 0;
    while i < args.len() {
        if args[i] == "--" {
            command = args[i + 1..].to_vec();
            break;
        }
        match args[i].as_str() {
            "--workspace" => workspace = Some(PathBuf::from(require_val(args, &mut i, "--workspace")?)),
            "--state-dir" => state_dir = Some(PathBuf::from(require_val(args, &mut i, "--state-dir")?)),
            "--config" => config_path = Some(PathBuf::from(require_val(args, &mut i, "--config")?)),
            "--level" => {
                let val = require_val(args, &mut i, "--level")?;
                level = Some(ActionLevel::from_str(&val)?);
            }
            "--timeout" => {
                let val = require_val(args, &mut i, "--timeout")?;
                cli_timeout = Some(parse_bounded_u64("--timeout", &val, 1, MAX_TIMEOUT_SECS)?);
            }
            "--max-cpu" => {
                let val = require_val(args, &mut i, "--max-cpu")?;
                cli_cpu = Some(parse_bounded_u64("--max-cpu", &val, 1, MAX_CPU_SECS)?);
            }
            "--max-memory-mb" => {
                let val = require_val(args, &mut i, "--max-memory-mb")?;
                cli_mem_mb = Some(parse_bounded_u64("--max-memory-mb", &val, MIN_MEMORY_MB, MAX_MEMORY_MB)?);
            }
            "--max-procs" => {
                let val = require_val(args, &mut i, "--max-procs")?;
                cli_procs = Some(parse_bounded_u64("--max-procs", &val, 1, MAX_PROCS)?);
            }
            "--max-file-mb" => {
                let val = require_val(args, &mut i, "--max-file-mb")?;
                cli_file_mb = Some(parse_bounded_u64("--max-file-mb", &val, 1, MAX_FILE_MB)?);
            }
            "--allow-net" => allow_net = true,
            "--confirm-human" => human_approved = true,
            "--taint" => {
                let val = require_val(args, &mut i, "--taint")?;
                let flag = TaintFlag::from_str(&val)?;
                if !taints.contains(&flag) {
                    taints.push(flag);
                }
            }
            other => return Err(format!("Unknown flag '{other}' for run (use '--' before command)")),
        }
        i += 1;
    }

    let ws = workspace.ok_or("Missing --workspace")?;
    let state = state_dir.ok_or("Missing --state-dir")?;
    if command.is_empty() {
        return Err("Missing command after '--'".into());
    }
    if !ws.exists() {
        return Err(format!("Workspace does not exist: {}", ws.display()));
    }
    validate_workspace_state_isolation(&ws, &state)?;
    fs::create_dir_all(&state).map_err(|e| format!("Failed creating state-dir: {e}"))?;

    let loaded = load_config(config_path.as_deref(), &state)?;
    let (loaded_path, cfg) = match loaded {
        Some((p, c)) => {
            validate_config_outside_workspace(&p, &ws)?;
            (Some(p), c)
        }
        None => (None, config::AvomConfig::default()),
    };

    let lvl = level
        .or(cfg.default_level)
        .ok_or("Missing --level (and no default_level configured in avom.toml)")?;
    let taint_strs: Vec<String> = taints.iter().map(|t| t.as_str().to_string()).collect();

    let ceiling_check = || -> Result<(Option<u64>, ResourceLimits), String> {
        let timeout = enforce_ceiling("timeout_secs", cli_timeout, cfg.timeout_secs)?;
        let limits = ResourceLimits {
            max_cpu_secs: enforce_ceiling("max_cpu_secs", cli_cpu, cfg.max_cpu_secs)?,
            max_memory_mb: enforce_ceiling("max_memory_mb", cli_mem_mb, cfg.max_memory_mb)?,
            max_procs: enforce_ceiling("max_procs", cli_procs, cfg.max_procs)?,
            max_file_mb: enforce_ceiling("max_file_mb", cli_file_mb, cfg.max_file_mb)?,
        };
        Ok((timeout, limits))
    }();

    let (effective_timeout, effective_rlimits) = match ceiling_check {
        Ok(pair) => pair,
        Err(reason) => {
            let entry = append_entry(
                &state,
                AuditEntryInput {
                    action: "run".into(),
                    level: lvl.as_str().into(),
                    taints: taint_strs.clone(),
                    decision: "DENY".into(),
                    reason: reason.clone(),
                    workspace: canonical_or_raw(&ws),
                    command: command.clone(),
                    snapshot_id: None,
                    exit_code: Some(126),
                },
            )
            .map_err(|e| format!("Audit write failed: {e}"))?;

            eprintln!("[AVOM Guard] DENIED");
            eprintln!("  level     : {lvl}");
            eprintln!("  reason    : {reason}");
            eprintln!("  audit_seq : #{} ({})", entry.seq, &entry.entry_hash[..16]);
            return Ok(126);
        }
    };

    let req = PolicyRequest {
        level: lvl,
        requested_allow_net: allow_net,
        policy_allow_net: cfg.allow_net,
        policy_max_level: cfg.effective_max_level(),
        taints: taints.clone(),
        human_approved,
        command: command.clone(),
        extra_deny_commands: cfg.deny_commands.clone(),
    };
    let decision = evaluate_policy(&req);

    if !decision.allowed {
        let entry = append_entry(
            &state,
            AuditEntryInput {
                action: "run".into(),
                level: lvl.as_str().into(),
                taints: taint_strs.clone(),
                decision: "DENY".into(),
                reason: decision.reason.clone(),
                workspace: canonical_or_raw(&ws),
                command: command.clone(),
                snapshot_id: None,
                exit_code: Some(126),
            },
        )
        .map_err(|e| format!("Audit write failed: {e}"))?;

        eprintln!("[AVOM Guard] DENIED");
        eprintln!("  level     : {lvl}");
        eprintln!(
            "  taints    : {}",
            if taint_strs.is_empty() { "NONE".into() } else { taint_strs.join(",") }
        );
        eprintln!("  reason    : {}", decision.reason);
        eprintln!("  audit_seq : #{} ({})", entry.seq, &entry.entry_hash[..16]);
        return Ok(126);
    }

    let pre = verify_chain(&state).map_err(|e| format!("Audit check failed: {e}"))?;
    if !pre.valid {
        return Err(format!("Refusing to execute with tampered audit log: {}", pre.message));
    }

    let snap_id = if decision.auto_snapshot {
        let snap = create_snapshot(&ws, &state, &format!("auto-{}", lvl.as_str()))
            .map_err(|e| format!("Auto-snapshot failed: {e}"))?;
        Some(snap.id)
    } else {
        None
    };

    let sb_cfg = SandboxConfig {
        workspace: ws.clone(),
        state_dir: state.clone(),
        workspace_writable: decision.workspace_writable,
        network_enabled: decision.network_enabled,
        command: command.clone(),
        extra_read_paths: cfg.allow_read.clone(),
        extra_write_paths: cfg.allow_write.clone(),
        timeout_secs: effective_timeout,
        rlimits: effective_rlimits,
    };

    let outcome = run_sandboxed(&sb_cfg).map_err(|e| format!("Sandbox execution failed: {e}"))?;
    let audit_reason = if outcome.timed_out {
        format!(
            "{} Execution timed out after {}s and was terminated (exit 124).",
            decision.reason,
            effective_timeout.unwrap_or(0)
        )
    } else if outcome.exit_code == 152 && effective_rlimits.max_cpu_secs.is_some() {
        format!("{} Terminated by RLIMIT_CPU (SIGXCPU).", decision.reason)
    } else if outcome.exit_code == 153 && effective_rlimits.max_file_mb.is_some() {
        format!("{} Terminated by RLIMIT_FSIZE (SIGXFSZ).", decision.reason)
    } else {
        decision.reason.clone()
    };

    let entry = append_entry_with_preverified(
        &state,
        AuditEntryInput {
            action: "run".into(),
            level: lvl.as_str().into(),
            taints: taint_strs.clone(),
            decision: "ALLOW".into(),
            reason: audit_reason,
            workspace: canonical_or_raw(&ws),
            command: command.clone(),
            snapshot_id: snap_id.clone(),
            exit_code: Some(outcome.exit_code),
        },
        true,
    )
    .map_err(|e| format!("Audit write failed: {e}"))?;

    eprintln!("[AVOM Guard] EXECUTED");
    eprintln!("  level       : {lvl} (rw={})", decision.workspace_writable);
    if let Some(p) = &loaded_path {
        eprintln!("  config      : {}", canonical_or_raw(p));
    }
    eprintln!(
        "  taints      : {}",
        if taint_strs.is_empty() { "NONE".into() } else { taint_strs.join(",") }
    );
    eprintln!(
        "  sandbox     : Landlock ABI v{} | Scope={} | Seccomp={} | NetNS={} | NoNewPrivs=1 | Dumpable=0",
        outcome.landlock_abi,
        if outcome.scope_isolated { "SIGNAL+UNIX" } else { "NONE" },
        if outcome.seccomp_active { "ACTIVE" } else { "NONE" },
        if outcome.netns_isolated { "ISOLATED" } else { "OPEN" }
    );
    if let Some(secs) = effective_timeout {
        eprintln!(
            "  timeout     : {secs}s{}",
            if outcome.timed_out { " (TIMED OUT)" } else { "" }
        );
    }
    if !effective_rlimits.is_empty() {
        eprintln!("  rlimits     : {}", effective_rlimits.summary());
    }
    eprintln!(
        "  snapshot_id : {}",
        snap_id.as_deref().unwrap_or("none")
    );
    eprintln!("  exit_code   : {}", outcome.exit_code);
    eprintln!("  audit_seq   : #{} ({})", entry.seq, &entry.entry_hash[..16]);

    Ok(outcome.exit_code)
}

fn cmd_snapshot(args: &[String]) -> Result<i32, String> {
    if args.is_empty() {
        return Err("Missing snapshot subcommand (create | list)".into());
    }
    match args[0].as_str() {
        "create" => {
            let mut workspace: Option<PathBuf> = None;
            let mut state_dir: Option<PathBuf> = None;
            let mut label = "manual".to_string();
            let mut i = 1;
            while i < args.len() {
                match args[i].as_str() {
                    "--workspace" => {
                        workspace = Some(PathBuf::from(require_val(args, &mut i, "--workspace")?))
                    }
                    "--state-dir" => {
                        state_dir = Some(PathBuf::from(require_val(args, &mut i, "--state-dir")?))
                    }
                    "--label" => label = require_val(args, &mut i, "--label")?,
                    other => return Err(format!("Unknown flag '{other}' for snapshot create")),
                }
                i += 1;
            }
            let ws = workspace.ok_or("Missing --workspace")?;
            let state = state_dir.ok_or("Missing --state-dir")?;
            validate_workspace_state_isolation(&ws, &state)?;
            let pre = verify_chain(&state).map_err(|e| format!("Audit check failed: {e}"))?;
            if !pre.valid {
                return Err(format!("Existing audit tampering detected before snapshot create: {}", pre.message));
            }
            let snap = create_snapshot(&ws, &state, &label)
                .map_err(|e| format!("Snapshot failed: {e}"))?;
            let entry = append_entry_with_preverified(
                &state,
                AuditEntryInput {
                    action: "snapshot_create".into(),
                    level: "L0".into(),
                    taints: vec![],
                    decision: "ALLOW".into(),
                    reason: format!("Created snapshot ({label})."),
                    workspace: canonical_or_raw(&ws),
                    command: vec!["avom-guard".into(), "snapshot".into(), "create".into()],
                    snapshot_id: Some(snap.id.clone()),
                    exit_code: Some(0),
                },
                true,
            )
            .map_err(|e| format!("Audit write failed: {e}"))?;
            println!(
                "[AVOM Guard] Snapshot created: {} (files={}, dirs={}, symlinks={}, label='{}', audit=#{})",
                snap.id, snap.file_count, snap.dir_count, snap.symlink_count, snap.label, entry.seq
            );
            Ok(0)
        }
        "list" => {
            let mut state_dir: Option<PathBuf> = None;
            let mut i = 1;
            while i < args.len() {
                match args[i].as_str() {
                    "--state-dir" => {
                        state_dir = Some(PathBuf::from(require_val(args, &mut i, "--state-dir")?))
                    }
                    other => return Err(format!("Unknown flag '{other}' for snapshot list")),
                }
                i += 1;
            }
            let state = state_dir.ok_or("Missing --state-dir")?;
            let snaps = list_snapshots(&state).map_err(|e| format!("List snapshots failed: {e}"))?;
            if snaps.is_empty() {
                println!("No snapshots recorded.");
            } else {
                for s in snaps {
                    println!(
                        "{}  files={}  dirs={}  symlinks={}  label={}",
                        s.id, s.file_count, s.dir_count, s.symlink_count, s.label
                    );
                }
            }
            Ok(0)
        }
        other => Err(format!("Unknown snapshot subcommand '{other}'")),
    }
}

fn cmd_rollback(args: &[String]) -> Result<i32, String> {
    let mut workspace: Option<PathBuf> = None;
    let mut state_dir: Option<PathBuf> = None;
    let mut snap_id: Option<String> = None;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--workspace" => {
                workspace = Some(PathBuf::from(require_val(args, &mut i, "--workspace")?))
            }
            "--state-dir" => {
                state_dir = Some(PathBuf::from(require_val(args, &mut i, "--state-dir")?))
            }
            "--id" => snap_id = Some(require_val(args, &mut i, "--id")?),
            "--latest" => snap_id = Some("latest".to_string()),
            other => return Err(format!("Unknown flag '{other}' for rollback")),
        }
        i += 1;
    }

    let ws = workspace.ok_or("Missing --workspace")?;
    let state = state_dir.ok_or("Missing --state-dir")?;
    validate_workspace_state_isolation(&ws, &state)?;
    let pre = verify_chain(&state).map_err(|e| format!("Audit check failed: {e}"))?;
    if !pre.valid {
        return Err(format!(
            "Refusing to rollback with tampered audit log: {}",
            pre.message
        ));
    }
    let report = rollback_snapshot(&ws, &state, snap_id.as_deref())
        .map_err(|e| format!("Rollback failed: {e}"))?;
    let entry = append_entry_with_preverified(
        &state,
        AuditEntryInput {
            action: "rollback".into(),
            level: "L3".into(),
            taints: vec![],
            decision: "ALLOW".into(),
            reason: format!(
                "Rolled back workspace to {} (restored={}, removed_extra={}, unchanged={}).",
                report.snapshot_id,
                report.restored_files,
                report.removed_extra_files,
                report.unchanged_files
            ),
            workspace: canonical_or_raw(&ws),
            command: vec!["avom-guard".into(), "rollback".into()],
            snapshot_id: Some(report.snapshot_id.clone()),
            exit_code: Some(0),
        },
        true,
    )
    .map_err(|e| format!("Audit write failed: {e}"))?;

    println!("[AVOM Guard] Instant Rollback COMPLETE");
    println!("  snapshot_id   : {}", report.snapshot_id);
    println!("  restored      : {} files", report.restored_files);
    println!("  removed_extra : {} entries", report.removed_extra_files);
    println!("  unchanged     : {} files", report.unchanged_files);
    println!("  audit_seq     : #{} ({})", entry.seq, &entry.entry_hash[..16]);
    Ok(0)
}

fn cmd_audit(args: &[String]) -> Result<i32, String> {
    if args.is_empty() {
        return Err("Missing audit subcommand (list | verify)".into());
    }
    match args[0].as_str() {
        "verify" => {
            let mut state_dir: Option<PathBuf> = None;
            let mut i = 1;
            while i < args.len() {
                match args[i].as_str() {
                    "--state-dir" => {
                        state_dir = Some(PathBuf::from(require_val(args, &mut i, "--state-dir")?))
                    }
                    other => return Err(format!("Unknown flag '{other}' for audit verify")),
                }
                i += 1;
            }
            let state = state_dir.ok_or("Missing --state-dir")?;
            let res = verify_chain(&state).map_err(|e| format!("Verify failed: {e}"))?;
            if res.valid {
                println!("[AVOM Guard] {}", res.message);
                Ok(0)
            } else {
                eprintln!("[AVOM Guard] TAMPER ALERT: {}", res.message);
                Ok(1)
            }
        }
        "list" => {
            let mut state_dir: Option<PathBuf> = None;
            let mut limit: Option<usize> = None;
            let mut i = 1;
            while i < args.len() {
                match args[i].as_str() {
                    "--state-dir" => {
                        state_dir = Some(PathBuf::from(require_val(args, &mut i, "--state-dir")?))
                    }
                    "--limit" => {
                        let v = require_val(args, &mut i, "--limit")?;
                        limit = Some(v.parse().map_err(|_| "Invalid --limit integer")?);
                    }
                    other => return Err(format!("Unknown flag '{other}' for audit list")),
                }
                i += 1;
            }
            let state = state_dir.ok_or("Missing --state-dir")?;
            let entries = list_entries(&state, limit).map_err(|e| format!("List failed: {e}"))?;
            for e in entries {
                println!(
                    "#{} [{}] {} lvl={} dec={} snap={} hash={}",
                    e.seq,
                    e.action,
                    e.command.join(" "),
                    e.level,
                    e.decision,
                    e.snapshot_id.as_deref().unwrap_or("-"),
                    &e.entry_hash[..12]
                );
            }
            Ok(0)
        }
        other => Err(format!("Unknown audit subcommand '{other}'")),
    }
}

fn cmd_config(args: &[String]) -> Result<i32, String> {
    if args.is_empty() {
        return Err("Missing config subcommand (validate)".into());
    }
    match args[0].as_str() {
        "validate" => {
            let mut config_path: Option<PathBuf> = None;
            let mut state_dir: Option<PathBuf> = None;
            let mut i = 1;
            while i < args.len() {
                match args[i].as_str() {
                    "--config" => {
                        config_path = Some(PathBuf::from(require_val(args, &mut i, "--config")?))
                    }
                    "--state-dir" => {
                        state_dir = Some(PathBuf::from(require_val(args, &mut i, "--state-dir")?))
                    }
                    other => return Err(format!("Unknown flag '{other}' for config validate")),
                }
                i += 1;
            }
            let cfg_file = config_path.ok_or("Missing --config")?;
            let state = state_dir.ok_or("Missing --state-dir")?;
            let Some((path, cfg)) = load_config(Some(&cfg_file), &state)? else {
                return Err("No config loaded.".into());
            };
            println!("[AVOM Guard] Config VALID: {}", canonical_or_raw(&path));
            println!(
                "  default_level : {}",
                cfg.default_level
                    .map(|l| l.as_str().to_string())
                    .unwrap_or_else(|| "none".into())
            );
            println!(
                "  max_level     : {}",
                cfg.max_level
                    .map(|l| l.as_str().to_string())
                    .unwrap_or_else(|| format!("default ({})", cfg.effective_max_level()))
            );
            println!("  allow_net     : {}", cfg.allow_net);
            println!(
                "  timeout_secs  : {}",
                cfg.timeout_secs
                    .map(|s| s.to_string())
                    .unwrap_or_else(|| "none".into())
            );
            let rlim = ResourceLimits {
                max_cpu_secs: cfg.max_cpu_secs,
                max_memory_mb: cfg.max_memory_mb,
                max_procs: cfg.max_procs,
                max_file_mb: cfg.max_file_mb,
            };
            println!("  rlimits       : {}", rlim.summary());
            println!(
                "  deny_commands : {}",
                if cfg.deny_commands.is_empty() {
                    "none".into()
                } else {
                    cfg.deny_commands.join(", ")
                }
            );
            println!("  allow_read    : {} paths", cfg.allow_read.len());
            println!("  allow_write   : {} paths", cfg.allow_write.len());
            Ok(0)
        }
        other => Err(format!("Unknown config subcommand '{other}'")),
    }
}

fn run_cli() -> Result<i32, String> {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 2 || matches!(args[1].as_str(), "-h" | "--help" | "help") {
        print_help();
        return Ok(0);
    }

    match args[1].as_str() {
        "init" => cmd_init(&args[2..]),
        "status" => cmd_status(&args[2..]),
        "config" => cmd_config(&args[2..]),
        "run" => cmd_run(&args[2..]),
        "snapshot" => cmd_snapshot(&args[2..]),
        "rollback" => cmd_rollback(&args[2..]),
        "audit" => cmd_audit(&args[2..]),
        other => Err(format!("Unknown command '{other}'. Run with --help.")),
    }
}

fn main() {
    match run_cli() {
        Ok(code) => process::exit(code),
        Err(err) => {
            eprintln!("[AVOM Guard] Error: {err}");
            process::exit(2);
        }
    }
}
