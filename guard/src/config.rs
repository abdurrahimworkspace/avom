use crate::policy::ActionLevel;
use std::collections::HashSet;
use std::fs;
use std::path::{Component, Path, PathBuf};

pub const MAX_TIMEOUT_SECS: u64 = 3600;
pub const MAX_CPU_SECS: u64 = 3600;
pub const MIN_MEMORY_MB: u64 = 16;
pub const MAX_MEMORY_MB: u64 = 65536;
pub const MAX_PROCS: u64 = 4096;
pub const MAX_FILE_MB: u64 = 10240;

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct AvomConfig {
    pub default_level: Option<ActionLevel>,
    pub max_level: Option<ActionLevel>,
    pub allow_net: bool,
    pub deny_commands: Vec<String>,
    pub timeout_secs: Option<u64>,
    pub max_cpu_secs: Option<u64>,
    pub max_memory_mb: Option<u64>,
    pub max_procs: Option<u64>,
    pub max_file_mb: Option<u64>,
    pub allow_read: Vec<PathBuf>,
    pub allow_write: Vec<PathBuf>,
}

impl AvomConfig {
    /// Fail-closed ceiling when no avom.toml exists: read-only L1 maximum, network OFF.
    pub fn effective_max_level(&self) -> ActionLevel {
        self.max_level
            .or(self.default_level)
            .unwrap_or(ActionLevel::L1)
    }
}

fn strip_comment_outside_quotes(line: &str) -> String {
    let mut out = String::with_capacity(line.len());
    let mut in_quotes = false;
    let mut escaped = false;
    for ch in line.chars() {
        if escaped {
            out.push(ch);
            escaped = false;
            continue;
        }
        if ch == '\\' && in_quotes {
            out.push(ch);
            escaped = true;
            continue;
        }
        if ch == '"' {
            in_quotes = !in_quotes;
            out.push(ch);
            continue;
        }
        if ch == '#' && !in_quotes {
            break;
        }
        out.push(ch);
    }
    out
}

fn bracket_delta_outside_quotes(s: &str) -> (i32, bool) {
    let mut delta = 0i32;
    let mut in_quotes = false;
    let mut escaped = false;
    for ch in s.chars() {
        if escaped {
            escaped = false;
            continue;
        }
        if ch == '\\' && in_quotes {
            escaped = true;
            continue;
        }
        if ch == '"' {
            in_quotes = !in_quotes;
            continue;
        }
        if !in_quotes {
            if ch == '[' {
                delta += 1;
            } else if ch == ']' {
                delta -= 1;
            }
        }
    }
    (delta, in_quotes)
}

fn split_top_level_once(s: &str, sep: char) -> Option<(&str, &str)> {
    let mut in_quotes = false;
    let mut escaped = false;
    for (idx, ch) in s.char_indices() {
        if escaped {
            escaped = false;
            continue;
        }
        if ch == '\\' && in_quotes {
            escaped = true;
            continue;
        }
        if ch == '"' {
            in_quotes = !in_quotes;
            continue;
        }
        if !in_quotes && ch == sep {
            return Some((&s[..idx], &s[idx + ch.len_utf8()..]));
        }
    }
    None
}

fn parse_toml_string(raw: &str) -> Result<String, String> {
    let s = raw.trim();
    if !s.starts_with('"') || !s.ends_with('"') || s.len() < 2 {
        return Err(format!("Expected double-quoted TOML string, got: {s}"));
    }
    let inner = &s[1..s.len() - 1];
    let mut out = String::with_capacity(inner.len());
    let mut chars = inner.chars();
    while let Some(ch) = chars.next() {
        if ch == '\\' {
            match chars.next() {
                Some('"') => out.push('"'),
                Some('\\') => out.push('\\'),
                Some('n') => out.push('\n'),
                Some('r') => out.push('\r'),
                Some('t') => out.push('\t'),
                Some(other) => return Err(format!("Unsupported escape '\\{other}' in TOML string")),
                None => return Err("Unterminated escape in TOML string".into()),
            }
        } else {
            out.push(ch);
        }
    }
    Ok(out)
}

fn parse_toml_bool(raw: &str) -> Result<bool, String> {
    match raw.trim() {
        "true" => Ok(true),
        "false" => Ok(false),
        other => Err(format!("Expected boolean (true/false), got: {other}")),
    }
}

fn parse_toml_u64(raw: &str) -> Result<u64, String> {
    let cleaned = raw.trim().replace('_', "");
    cleaned
        .parse::<u64>()
        .map_err(|_| format!("Expected unsigned integer, got: {}", raw.trim()))
}

fn parse_toml_string_array(raw: &str) -> Result<Vec<String>, String> {
    let s = raw.trim();
    if !s.starts_with('[') || !s.ends_with(']') {
        return Err(format!("Expected array '[...]', got: {s}"));
    }
    let inner = s[1..s.len() - 1].trim();
    if inner.is_empty() {
        return Ok(Vec::new());
    }

    let mut items = Vec::new();
    let mut start = 0usize;
    let mut in_quotes = false;
    let mut escaped = false;
    for (idx, ch) in inner.char_indices() {
        if escaped {
            escaped = false;
            continue;
        }
        if ch == '\\' && in_quotes {
            escaped = true;
            continue;
        }
        if ch == '"' {
            in_quotes = !in_quotes;
            continue;
        }
        if !in_quotes && ch == ',' {
            let elem = inner[start..idx].trim();
            if elem.is_empty() {
                return Err("Unexpected empty element in TOML array".into());
            }
            items.push(parse_toml_string(elem)?);
            start = idx + 1;
        }
    }
    let tail = inner[start..].trim();
    if !tail.is_empty() {
        items.push(parse_toml_string(tail)?);
    }
    Ok(items)
}

pub fn parse_toml_str(src: &str) -> Result<AvomConfig, String> {
    let mut cfg = AvomConfig::default();
    let mut section = String::new();
    let mut seen_keys = HashSet::<String>::new();

    let mut lines_iter = src.lines().enumerate().peekable();
    while let Some((line_idx, raw_line)) = lines_iter.next() {
        let stripped = strip_comment_outside_quotes(raw_line);
        let trimmed = stripped.trim();
        if trimmed.is_empty() {
            continue;
        }

        if trimmed.starts_with('[') && trimmed.ends_with(']') && !trimmed.contains('=') {
            let sec_name = trimmed[1..trimmed.len() - 1].trim();
            if !matches!(sec_name, "policy" | "sandbox") {
                return Err(format!(
                    "Unknown section '[{sec_name}]' at line {} (allowed: [policy], [sandbox])",
                    line_idx + 1
                ));
            }
            section = sec_name.to_string();
            continue;
        }

        if section.is_empty() {
            return Err(format!(
                "Key-value entry at line {} must appear inside [policy] or [sandbox]",
                line_idx + 1
            ));
        }

        // Accumulate multi-line array values if brackets are open
        let mut stmt = trimmed.to_string();
        let (mut depth, in_q) = bracket_delta_outside_quotes(&stmt);
        if in_q {
            return Err(format!("Unterminated string at line {}", line_idx + 1));
        }
        while depth > 0 {
            let Some((next_idx, next_raw)) = lines_iter.next() else {
                return Err(format!("Unterminated array starting at line {}", line_idx + 1));
            };
            let next_clean = strip_comment_outside_quotes(next_raw);
            let next_trim = next_clean.trim();
            if next_trim.is_empty() {
                continue;
            }
            stmt.push(' ');
            stmt.push_str(next_trim);
            let (d, q) = bracket_delta_outside_quotes(next_trim);
            if q {
                return Err(format!("Unterminated string at line {}", next_idx + 1));
            }
            depth += d;
        }
        if depth < 0 {
            return Err(format!("Unexpected closing ']' at line {}", line_idx + 1));
        }

        let Some((raw_key, raw_val)) = split_top_level_once(&stmt, '=') else {
            return Err(format!("Malformed TOML statement at line {}: {stmt}", line_idx + 1));
        };
        let key = raw_key.trim();
        let val = raw_val.trim();
        if key.is_empty() || val.is_empty() {
            return Err(format!("Empty key or value at line {}", line_idx + 1));
        }

        let full_key = format!("{section}.{key}");
        if !seen_keys.insert(full_key.clone()) {
            return Err(format!("Duplicate key '{full_key}' at line {}", line_idx + 1));
        }

        match full_key.as_str() {
            "policy.default_level" => {
                let s = parse_toml_string(val)?;
                cfg.default_level = Some(ActionLevel::from_str(&s)?);
            }
            "policy.max_level" => {
                let s = parse_toml_string(val)?;
                cfg.max_level = Some(ActionLevel::from_str(&s)?);
            }
            "policy.allow_net" => {
                cfg.allow_net = parse_toml_bool(val)?;
            }
            "policy.deny_commands" => {
                cfg.deny_commands = parse_toml_string_array(val)?;
            }
            "sandbox.timeout_secs" => {
                cfg.timeout_secs = Some(parse_toml_u64(val)?);
            }
            "sandbox.max_cpu_secs" => {
                cfg.max_cpu_secs = Some(parse_toml_u64(val)?);
            }
            "sandbox.max_memory_mb" => {
                cfg.max_memory_mb = Some(parse_toml_u64(val)?);
            }
            "sandbox.max_procs" => {
                cfg.max_procs = Some(parse_toml_u64(val)?);
            }
            "sandbox.max_file_mb" => {
                cfg.max_file_mb = Some(parse_toml_u64(val)?);
            }
            "sandbox.allow_read" => {
                let arr = parse_toml_string_array(val)?;
                cfg.allow_read = arr.into_iter().map(PathBuf::from).collect();
            }
            "sandbox.allow_write" => {
                let arr = parse_toml_string_array(val)?;
                cfg.allow_write = arr.into_iter().map(PathBuf::from).collect();
            }
            other => {
                return Err(format!(
                    "Unknown config key '{other}' at line {} (fail-closed)",
                    line_idx + 1
                ));
            }
        }
    }

    Ok(cfg)
}

fn is_path_absolute_cross_platform(p: &Path) -> bool {
    if p.is_absolute() {
        return true;
    }
    let s = p.to_string_lossy();
    s.starts_with('/')
}

pub fn normalize_path_lexical(p: &Path) -> Result<PathBuf, String> {
    // Reject any '..' traversal before resolving symlinks or ancestors
    for comp in p.components() {
        if matches!(comp, Component::ParentDir) {
            return Err(format!(
                "Path traversal '..' is forbidden in avom.toml path: {}",
                p.display()
            ));
        }
    }

    let use_os_canonicalize = cfg!(unix) || matches!(p.components().next(), Some(Component::Prefix(_)));
    let resolved = if use_os_canonicalize {
        if p.exists() {
            fs::canonicalize(p).unwrap_or_else(|_| p.to_path_buf())
        } else {
            // Canonicalize nearest existing ancestor so symlinked parents (e.g. /tmp) match
            let mut cur = p.to_path_buf();
            let mut tail = Vec::new();
            while !cur.exists() {
                let Some(name) = cur.file_name().map(|s| s.to_os_string()) else {
                    break;
                };
                tail.push(name);
                if !cur.pop() {
                    break;
                }
            }
            let mut base = if cur.exists() {
                fs::canonicalize(&cur).unwrap_or(cur)
            } else {
                cur
            };
            for seg in tail.into_iter().rev() {
                base.push(seg);
            }
            base
        }
    } else {
        p.to_path_buf()
    };

    let mut out = PathBuf::new();
    for comp in resolved.components() {
        match comp {
            Component::Prefix(pre) => out.push(pre.as_os_str()),
            Component::RootDir => out.push(Component::RootDir.as_os_str()),
            Component::CurDir => {}
            Component::ParentDir => {
                return Err(format!(
                    "Path traversal '..' is forbidden in avom.toml path: {}",
                    p.display()
                ));
            }
            Component::Normal(seg) => out.push(seg),
        }
    }
    Ok(out)
}

fn validate_extra_path(p: &Path, norm_state: &Path) -> Result<(), String> {
    if !is_path_absolute_cross_platform(p) {
        return Err(format!(
            "Path in avom.toml must be absolute, got: {}",
            p.display()
        ));
    }

    let norm = normalize_path_lexical(p)?;
    let raw_slash = norm.to_string_lossy().replace('\\', "/");

    let has_normal = norm
        .components()
        .any(|c| matches!(c, Component::Normal(_)));
    if raw_slash == "/" || !has_normal {
        return Err("Granting a filesystem root ('/') in avom.toml is strictly forbidden.".into());
    }

    // Forbidden sensitive OS roots
    for forbidden_root in ["/etc", "/root", "/proc", "/sys"] {
        if raw_slash == forbidden_root || raw_slash.starts_with(&format!("{forbidden_root}/")) {
            return Err(format!(
                "Path '{}' touches forbidden system root '{forbidden_root}'.",
                p.display()
            ));
        }
    }

    // Forbidden credential directory components
    for part in raw_slash.split('/') {
        if matches!(part, ".ssh" | ".gnupg" | ".aws") {
            return Err(format!(
                "Path '{}' contains forbidden credential component '{part}'.",
                p.display()
            ));
        }
    }

    // Never allow exposing state_dir, anything inside it, or any parent of state_dir
    if norm == norm_state || norm.starts_with(norm_state) || norm_state.starts_with(&norm) {
        return Err(format!(
            "Path '{}' overlaps protected AVOM Guard state_dir '{}'.",
            p.display(),
            norm_state.display()
        ));
    }

    if crate::sandbox::is_secret_path(&norm) {
        return Err(format!(
            "Path '{}' points to a secret/credential file or directory and cannot be exposed in avom.toml.",
            p.display()
        ));
    }

    Ok(())
}

pub fn validate_workspace_state_isolation(workspace: &Path, state_dir: &Path) -> Result<(), String> {
    let norm_ws = normalize_path_lexical(workspace)?;
    let norm_state = normalize_path_lexical(state_dir)?;

    if norm_state == norm_ws {
        return Err(format!(
            "state-dir '{}' cannot be the same directory as workspace '{}'.",
            norm_state.display(),
            norm_ws.display()
        ));
    }
    if norm_state.starts_with(&norm_ws) {
        return Err(format!(
            "state-dir '{}' cannot reside inside workspace '{}': AI sandbox would control its own policy/snapshots/audit log.",
            norm_state.display(),
            norm_ws.display()
        ));
    }
    if norm_ws.starts_with(&norm_state) {
        return Err(format!(
            "workspace '{}' cannot reside inside protected state-dir '{}'.",
            norm_ws.display(),
            norm_state.display()
        ));
    }
    Ok(())
}

pub fn validate_config_outside_workspace(config_path: &Path, workspace: &Path) -> Result<(), String> {
    let norm_cfg = normalize_path_lexical(config_path)?;
    let norm_ws = normalize_path_lexical(workspace)?;
    if norm_cfg == norm_ws || norm_cfg.starts_with(&norm_ws) {
        return Err(format!(
            "Config file '{}' cannot reside inside AI workspace '{}': avom.toml must be human-controlled outside workspace.",
            norm_cfg.display(),
            norm_ws.display()
        ));
    }
    Ok(())
}

pub fn validate_config(cfg: &AvomConfig, state_dir: &Path) -> Result<(), String> {
    if let Some(lvl) = cfg.default_level {
        if matches!(lvl, ActionLevel::L3 | ActionLevel::L4) {
            return Err(format!(
                "default_level in avom.toml cannot be L3 or L4 (got {lvl}; only L0, L1, or L2 allowed)."
            ));
        }
    }
    if let Some(max_lvl) = cfg.max_level {
        if max_lvl == ActionLevel::L4 {
            return Err(
                "max_level in avom.toml cannot be L4 (L4 is permanently forbidden for AI agents)."
                    .into(),
            );
        }
        if let Some(def_lvl) = cfg.default_level {
            if def_lvl > max_lvl {
                return Err(format!(
                    "default_level ({def_lvl}) cannot exceed max_level ({max_lvl}) in avom.toml."
                ));
            }
        }
    }

    if let Some(secs) = cfg.timeout_secs {
        if secs == 0 || secs > MAX_TIMEOUT_SECS {
            return Err(format!(
                "timeout_secs in avom.toml must be between 1 and {MAX_TIMEOUT_SECS}, got {secs}."
            ));
        }
    }
    if let Some(v) = cfg.max_cpu_secs {
        if v == 0 || v > MAX_CPU_SECS {
            return Err(format!(
                "max_cpu_secs in avom.toml must be between 1 and {MAX_CPU_SECS}, got {v}."
            ));
        }
    }
    if let Some(v) = cfg.max_memory_mb {
        if !(MIN_MEMORY_MB..=MAX_MEMORY_MB).contains(&v) {
            return Err(format!(
                "max_memory_mb in avom.toml must be between {MIN_MEMORY_MB} and {MAX_MEMORY_MB}, got {v}."
            ));
        }
    }
    if let Some(v) = cfg.max_procs {
        if v == 0 || v > MAX_PROCS {
            return Err(format!(
                "max_procs in avom.toml must be between 1 and {MAX_PROCS}, got {v}."
            ));
        }
    }
    if let Some(v) = cfg.max_file_mb {
        if v == 0 || v > MAX_FILE_MB {
            return Err(format!(
                "max_file_mb in avom.toml must be between 1 and {MAX_FILE_MB}, got {v}."
            ));
        }
    }

    for cmd in &cfg.deny_commands {
        if cmd.trim().is_empty() {
            return Err("deny_commands in avom.toml cannot contain empty entries.".into());
        }
    }

    let norm_state = normalize_path_lexical(state_dir)?;
    for p in &cfg.allow_read {
        validate_extra_path(p, &norm_state)?;
    }
    for p in &cfg.allow_write {
        validate_extra_path(p, &norm_state)?;
    }

    Ok(())
}

pub fn load_config(
    explicit_path: Option<&Path>,
    state_dir: &Path,
) -> Result<Option<(PathBuf, AvomConfig)>, String> {
    let target = match explicit_path {
        Some(p) => {
            if !p.exists() {
                return Err(format!("Config file not found: {}", p.display()));
            }
            p.to_path_buf()
        }
        None => {
            let auto = state_dir.join("avom.toml");
            if !auto.exists() {
                return Ok(None);
            }
            auto
        }
    };

    let raw = fs::read_to_string(&target)
        .map_err(|e| format!("Failed reading config '{}': {e}", target.display()))?;
    let cfg = parse_toml_str(&raw)?;
    validate_config(&cfg, state_dir)?;
    Ok(Some((target, cfg)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_valid_full_toml_with_comments_and_multiline_array() {
        let raw = r#"
# Project policy for AVOM demo
[policy]
default_level = "L1" # Safe default
allow_net = false
deny_commands = [
  "nc",
  "ssh", # block interactive ssh
]

[sandbox]
timeout_secs = 45
allow_read = ["/opt/shared-sdk"]
allow_write = ["/var/tmp/build-cache"]
"#;
        let cfg = parse_toml_str(raw).unwrap();
        assert_eq!(cfg.default_level, Some(ActionLevel::L1));
        assert!(!cfg.allow_net);
        assert_eq!(cfg.deny_commands, vec!["nc", "ssh"]);
        assert_eq!(cfg.timeout_secs, Some(45));
        assert_eq!(cfg.allow_read, vec![PathBuf::from("/opt/shared-sdk")]);
        assert_eq!(cfg.allow_write, vec![PathBuf::from("/var/tmp/build-cache")]);

        validate_config(&cfg, Path::new("/tmp/avom-state")).unwrap();
    }

    #[test]
    fn test_rejects_high_default_levels() {
        for bad in ["L3", "L4"] {
            let raw = format!("[policy]\ndefault_level = \"{bad}\"\n");
            let cfg = parse_toml_str(&raw).unwrap();
            let err = validate_config(&cfg, Path::new("/tmp/avom-state")).unwrap_err();
            assert!(err.contains("cannot be L3 or L4"), "unexpected err: {err}");
        }
    }

    #[test]
    fn test_rejects_unknown_section_and_key() {
        let bad_sec = "[unknown]\nfoo = \"bar\"\n";
        assert!(parse_toml_str(bad_sec).is_err());

        let bad_key = "[policy]\nmagic_bypass = true\n";
        assert!(parse_toml_str(bad_key).is_err());
    }

    #[test]
    fn test_rejects_forbidden_paths() {
        let state = Path::new("/tmp/avom-state");
        for bad_path in [
            "/",
            "/etc",
            "/etc/shadow",
            "/home/user/.ssh",
            "/home/user/.aws/credentials",
            "/tmp/avom-state",
            "/tmp/avom-state/snapshots",
            "/tmp",
            "relative/path",
        ] {
            let raw = format!("[sandbox]\nallow_read = [\"{bad_path}\"]\n");
            let cfg = parse_toml_str(&raw).unwrap();
            assert!(
                validate_config(&cfg, state).is_err(),
                "expected rejection for path: {bad_path}"
            );
        }
    }

    #[test]
    fn test_rejects_invalid_timeouts() {
        for bad in [0u64, 9999u64] {
            let raw = format!("[sandbox]\ntimeout_secs = {bad}\n");
            let cfg = parse_toml_str(&raw).unwrap();
            assert!(validate_config(&cfg, Path::new("/tmp/avom-state")).is_err());
        }
    }

    #[test]
    fn test_rlimits_parsing_and_validation() {
        let raw = r#"
[sandbox]
max_cpu_secs = 10
max_memory_mb = 512
max_procs = 128
max_file_mb = 50
"#;
        let cfg = parse_toml_str(raw).unwrap();
        assert_eq!(cfg.max_cpu_secs, Some(10));
        assert_eq!(cfg.max_memory_mb, Some(512));
        assert_eq!(cfg.max_procs, Some(128));
        assert_eq!(cfg.max_file_mb, Some(50));
        validate_config(&cfg, Path::new("/tmp/avom-state")).unwrap();

        for bad in [
            "[sandbox]\nmax_cpu_secs = 0\n",
            "[sandbox]\nmax_memory_mb = 4\n",
            "[sandbox]\nmax_memory_mb = 999999\n",
            "[sandbox]\nmax_procs = 0\n",
            "[sandbox]\nmax_file_mb = 0\n",
        ] {
            let c = parse_toml_str(bad).unwrap();
            assert!(
                validate_config(&c, Path::new("/tmp/avom-state")).is_err(),
                "expected rejection for: {bad}"
            );
        }
    }

    #[test]
    fn test_workspace_state_isolation_and_config_outside_workspace() {
        let base = std::env::temp_dir().join("avom_iso_test");
        let ws = base.join("ws");
        let state = base.join("state");
        let _ = fs::remove_dir_all(&base);
        fs::create_dir_all(&ws).unwrap();
        fs::create_dir_all(&state).unwrap();

        validate_workspace_state_isolation(&ws, &state).unwrap();
        assert!(validate_workspace_state_isolation(&ws, &ws).is_err());
        assert!(validate_workspace_state_isolation(&ws, &ws.join(".avom-guard")).is_err());
        assert!(validate_workspace_state_isolation(&state.join("nested-ws"), &state).is_err());

        assert!(validate_config_outside_workspace(&ws.join("avom.toml"), &ws).is_err());
        validate_config_outside_workspace(&state.join("avom.toml"), &ws).unwrap();

        let _ = fs::remove_dir_all(&base);
    }

    #[test]
    fn test_max_level_parsing_validation_and_defaults() {
        let empty = AvomConfig::default();
        assert_eq!(empty.effective_max_level(), ActionLevel::L1);
        assert!(!empty.allow_net);

        let valid = parse_toml_str("[policy]\ndefault_level = \"L1\"\nmax_level = \"L3\"\nallow_net = true\n").unwrap();
        assert_eq!(valid.max_level, Some(ActionLevel::L3));
        assert_eq!(valid.effective_max_level(), ActionLevel::L3);
        validate_config(&valid, Path::new("/tmp/avom-state")).unwrap();

        let l4_max = parse_toml_str("[policy]\nmax_level = \"L4\"\n").unwrap();
        assert!(validate_config(&l4_max, Path::new("/tmp/avom-state")).is_err());

        let inverted = parse_toml_str("[policy]\ndefault_level = \"L2\"\nmax_level = \"L1\"\n").unwrap();
        assert!(validate_config(&inverted, Path::new("/tmp/avom-state")).is_err());
    }
}
