use std::fmt;
use std::path::Path;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum ActionLevel {
    L0,
    L1,
    L2,
    L3,
    L4,
}

impl ActionLevel {
    pub fn from_str(s: &str) -> Result<Self, String> {
        match s.trim().to_ascii_uppercase().as_str() {
            "L0" => Ok(Self::L0),
            "L1" => Ok(Self::L1),
            "L2" => Ok(Self::L2),
            "L3" => Ok(Self::L3),
            "L4" => Ok(Self::L4),
            _ => Err(format!("Invalid action level '{s}'. Expected L0, L1, L2, L3, or L4.")),
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::L0 => "L0",
            Self::L1 => "L1",
            Self::L2 => "L2",
            Self::L3 => "L3",
            Self::L4 => "L4",
        }
    }
}

impl fmt::Display for ActionLevel {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.as_str())
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TaintFlag {
    Untrusted,
    Secret,
}

impl TaintFlag {
    pub fn from_str(s: &str) -> Result<Self, String> {
        match s.trim().to_ascii_lowercase().as_str() {
            "untrusted" => Ok(Self::Untrusted),
            "secret" => Ok(Self::Secret),
            _ => Err(format!("Invalid taint flag '{s}'. Expected 'untrusted' or 'secret'.")),
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Untrusted => "UNTRUSTED",
            Self::Secret => "SECRET",
        }
    }
}

#[derive(Debug, Clone)]
pub struct PolicyRequest {
    pub level: ActionLevel,
    pub requested_allow_net: bool,
    pub policy_allow_net: bool,
    pub policy_max_level: ActionLevel,
    pub taints: Vec<TaintFlag>,
    pub human_approved: bool,
    pub command: Vec<String>,
    pub extra_deny_commands: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PolicyDecision {
    pub allowed: bool,
    pub workspace_writable: bool,
    pub network_enabled: bool,
    pub auto_snapshot: bool,
    pub reason: String,
}

fn deny(reason: impl Into<String>) -> PolicyDecision {
    PolicyDecision {
        allowed: false,
        workspace_writable: false,
        network_enabled: false,
        auto_snapshot: false,
        reason: reason.into(),
    }
}

fn split_shell_command_tokens(script: &str) -> Vec<Vec<String>> {
    let mut commands = Vec::new();
    let mut current = Vec::new();
    let mut cur_tok = String::new();
    let mut in_single = false;
    let mut in_double = false;
    let mut escaped = false;

    let chars: Vec<char> = script.chars().collect();
    let mut i = 0;
    while i < chars.len() {
        let ch = chars[i];
        if escaped {
            cur_tok.push(ch);
            escaped = false;
            i += 1;
            continue;
        }
        if ch == '\\' && !in_single {
            escaped = true;
            i += 1;
            continue;
        }
        if ch == '\'' && !in_double {
            in_single = !in_single;
            i += 1;
            continue;
        }
        if ch == '"' && !in_single {
            in_double = !in_double;
            i += 1;
            continue;
        }
        if !in_single && !in_double {
            if matches!(ch, ';' | '|' | '&' | '\n' | '(' | ')' | '`') {
                if !cur_tok.is_empty() {
                    current.push(std::mem::take(&mut cur_tok));
                }
                if !current.is_empty() {
                    commands.push(std::mem::take(&mut current));
                }
                i += 1;
                continue;
            }
            if ch == '$' && i + 1 < chars.len() && chars[i + 1] == '(' {
                if !cur_tok.is_empty() {
                    current.push(std::mem::take(&mut cur_tok));
                }
                if !current.is_empty() {
                    commands.push(std::mem::take(&mut current));
                }
                i += 2;
                continue;
            }
            if ch.is_whitespace() {
                if !cur_tok.is_empty() {
                    current.push(std::mem::take(&mut cur_tok));
                }
                i += 1;
                continue;
            }
        }
        cur_tok.push(ch);
        i += 1;
    }
    if !cur_tok.is_empty() {
        current.push(cur_tok);
    }
    if !current.is_empty() {
        commands.push(current);
    }
    commands
}

fn resolved_binary_index(cmd: &[String]) -> Option<usize> {
    let mut idx = 0;
    while idx < cmd.len() {
        let base = Path::new(&cmd[idx])
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or(&cmd[idx]);
        match base {
            "env" => {
                idx += 1;
                while idx < cmd.len() {
                    let a = cmd[idx].as_str();
                    if a == "--" {
                        idx += 1;
                        break;
                    }
                    if matches!(a, "-u" | "-C" | "-S" | "--unset" | "--chdir") {
                        idx += 2;
                        continue;
                    }
                    if a.starts_with('-') || a.contains('=') {
                        idx += 1;
                        continue;
                    }
                    break;
                }
            }
            "nohup" | "setsid" | "time" => {
                idx += 1;
                while idx < cmd.len() && cmd[idx].starts_with('-') {
                    let a = cmd[idx].as_str();
                    idx += 1;
                    if a == "--" {
                        break;
                    }
                }
            }
            "nice" => {
                idx += 1;
                while idx < cmd.len() && cmd[idx].starts_with('-') {
                    let a = cmd[idx].as_str();
                    idx += 1;
                    if a == "--" {
                        break;
                    }
                    if a == "-n" || a == "--adjustment" {
                        idx += 1;
                    }
                }
            }
            "timeout" => {
                idx += 1;
                while idx < cmd.len() && cmd[idx].starts_with('-') {
                    let a = cmd[idx].as_str();
                    idx += 1;
                    if a == "--" {
                        break;
                    }
                    if matches!(a, "-k" | "-s" | "--kill-after" | "--signal") {
                        idx += 1;
                    }
                }
                // Skip DURATION token before wrapped command
                if idx < cmd.len() {
                    idx += 1;
                }
            }
            "stdbuf" | "ionice" | "chrt" | "taskset" => {
                let is_chrt_or_taskset = matches!(base, "chrt" | "taskset");
                idx += 1;
                while idx < cmd.len() && cmd[idx].starts_with('-') {
                    let a = cmd[idx].as_str();
                    idx += 1;
                    if a == "--" {
                        break;
                    }
                    if matches!(a, "-i" | "-o" | "-e" | "-c" | "-n" | "-p") {
                        idx += 1;
                    }
                }
                if is_chrt_or_taskset && idx < cmd.len() && idx + 1 < cmd.len() {
                    let cur = cmd[idx].as_str();
                    if cur.chars().all(|c| c.is_ascii_alphanumeric() || c == ',' || c == '-') && cur != "--" {
                        if base == "taskset" || cur.chars().all(|c| c.is_ascii_digit()) {
                            idx += 1;
                        }
                    }
                }
            }
            _ => return Some(idx),
        }
    }
    None
}

fn resolved_binary_basename(cmd: &[String]) -> Option<&str> {
    let idx = resolved_binary_index(cmd)?;
    Some(
        Path::new(&cmd[idx])
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or(&cmd[idx]),
    )
}

fn is_escalation_name(name: &str) -> bool {
    matches!(name.to_ascii_lowercase().as_str(), "sudo" | "su" | "pkexec" | "doas")
}

fn is_escalation_binary(cmd: &[String]) -> bool {
    resolved_binary_basename(cmd)
        .map(is_escalation_name)
        .unwrap_or(false)
}

fn matches_extra_deny_name(name: &str, extra_deny: &[String]) -> bool {
    let lower = Path::new(name)
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or(name)
        .to_ascii_lowercase();
    for denied in extra_deny {
        let denied_base = Path::new(denied.trim())
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or(denied.trim())
            .to_ascii_lowercase();
        if !denied_base.is_empty() && denied_base == lower {
            return true;
        }
    }
    false
}

fn matches_extra_deny(cmd: &[String], extra_deny: &[String]) -> Option<String> {
    let base = resolved_binary_basename(cmd)?;
    if matches_extra_deny_name(base, extra_deny) {
        Some(base.to_string())
    } else {
        None
    }
}

fn shell_subcommand_violation(cmd: &[String], extra_deny: &[String]) -> Option<(bool, String)> {
    let bin_idx = resolved_binary_index(cmd)?;
    let base = Path::new(&cmd[bin_idx])
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or(&cmd[bin_idx])
        .to_ascii_lowercase();
    if !matches!(base.as_str(), "sh" | "bash" | "dash" | "zsh" | "ash" | "ksh") {
        return None;
    }
    let mut script_arg: Option<&str> = None;
    let mut j = bin_idx + 1;
    while j < cmd.len() {
        let a = cmd[j].as_str();
        if a == "--" {
            break;
        }
        if a.starts_with('-') && !a.starts_with("--") && a.contains('c') {
            if j + 1 < cmd.len() {
                script_arg = Some(cmd[j + 1].as_str());
            }
            break;
        }
        j += 1;
    }
    let script = script_arg?;
    for sub in split_shell_command_tokens(script) {
        if let Some(sub_base) = resolved_binary_basename(&sub) {
            if is_escalation_name(sub_base) {
                return Some((true, sub_base.to_string()));
            }
            if matches_extra_deny_name(sub_base, extra_deny) {
                return Some((false, sub_base.to_string()));
            }
        }
    }
    None
}

/// Deterministic security policy evaluation. Cannot be overridden by prompts or agents.
pub fn evaluate_policy(req: &PolicyRequest) -> PolicyDecision {
    if req.command.is_empty() {
        return deny("Empty command rejected by Policy Engine.");
    }

    if is_escalation_binary(&req.command) {
        return deny("Privilege escalation utilities (sudo/su/pkexec/doas) are forbidden under AVOM Guard.");
    }

    if let Some(matched) = matches_extra_deny(&req.command, &req.extra_deny_commands) {
        return deny(format!(
            "Command '{matched}' is explicitly denied by avom.toml policy."
        ));
    }

    if let Some((is_esc, matched)) = shell_subcommand_violation(&req.command, &req.extra_deny_commands) {
        if is_esc {
            return deny(format!(
                "Privilege escalation utility '{matched}' inside shell subcommand is forbidden under AVOM Guard."
            ));
        }
        return deny(format!(
            "Command '{matched}' inside shell subcommand is explicitly denied by avom.toml policy."
        ));
    }

    let has_untrusted = req.taints.contains(&TaintFlag::Untrusted);
    let has_secret = req.taints.contains(&TaintFlag::Secret);
    let is_tainted = has_untrusted || has_secret;

    if req.level == ActionLevel::L4 {
        return deny("L4 security/policy modification is permanently forbidden for AI agents.");
    }

    if req.level > req.policy_max_level {
        return deny(format!(
            "Requested level {} exceeds human-configured avom.toml ceiling (max_level={}).",
            req.level, req.policy_max_level
        ));
    }

    if req.requested_allow_net && !req.policy_allow_net {
        return deny(
            "Network access (--allow-net) denied: only human-owned avom.toml with allow_net = true may authorize network.",
        );
    }

    let allow_net_clean = req.policy_allow_net && !is_tainted;

    match req.level {
        ActionLevel::L4 => {
            deny("L4 security/policy modification is permanently forbidden for AI agents.")
        }
        ActionLevel::L3 => {
            if has_untrusted {
                return deny(
                    "L3 destructive/sensitive actions are blocked in UNTRUSTED/quarantined sessions to prevent prompt injection escalation.",
                );
            }
            if req.requested_allow_net && has_secret {
                return deny(
                    "Network access (--allow-net) denied for SECRET-tainted session to prevent data exfiltration.",
                );
            }
            if !req.human_approved {
                return deny(
                    "L3 requires explicit hardware/human confirmation (--confirm-human).",
                );
            }
            PolicyDecision {
                allowed: true,
                workspace_writable: true,
                network_enabled: allow_net_clean,
                auto_snapshot: true,
                reason: if is_tainted && req.policy_allow_net {
                    "L3 approved with explicit human confirmation and pre-execution auto-snapshot (network forced OFF due to taint).".into()
                } else {
                    "L3 approved with explicit human confirmation and pre-execution auto-snapshot.".into()
                },
            }
        }
        ActionLevel::L2 => {
            if req.requested_allow_net && is_tainted {
                return deny(
                    "Network access (--allow-net) denied for tainted session (UNTRUSTED/SECRET) to prevent data exfiltration.",
                );
            }
            PolicyDecision {
                allowed: true,
                workspace_writable: true,
                network_enabled: allow_net_clean,
                auto_snapshot: true,
                reason: if is_tainted {
                    "L2 allowed inside sandbox with pre-execution auto-snapshot (network forced OFF due to taint).".into()
                } else {
                    "L2 allowed inside sandbox with pre-execution auto-snapshot.".into()
                },
            }
        }
        ActionLevel::L0 | ActionLevel::L1 => {
            if req.requested_allow_net && is_tainted {
                return deny(
                    "Network access (--allow-net) denied for tainted session (UNTRUSTED/SECRET) to prevent data exfiltration.",
                );
            }
            PolicyDecision {
                allowed: true,
                workspace_writable: false,
                network_enabled: allow_net_clean,
                auto_snapshot: false,
                reason: format!("{} read-only/workspace-control action allowed.", req.level),
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cmd(s: &[&str]) -> Vec<String> {
        s.iter().map(|x| x.to_string()).collect()
    }

    #[test]
    fn test_l4_always_denied() {
        let dec = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L4,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L3,
            taints: vec![],
            human_approved: true,
            command: cmd(&["sh", "-c", "echo hi"]),
            extra_deny_commands: vec![],
        });
        assert!(!dec.allowed);
    }

    #[test]
    fn test_l3_rules() {
        let no_confirm = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L3,
            taints: vec![],
            human_approved: false,
            command: cmd(&["rm", "file.txt"]),
            extra_deny_commands: vec![],
        });
        assert!(!no_confirm.allowed);

        let untrusted_with_confirm = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L3,
            taints: vec![TaintFlag::Untrusted],
            human_approved: true,
            command: cmd(&["rm", "file.txt"]),
            extra_deny_commands: vec![],
        });
        assert!(!untrusted_with_confirm.allowed);

        let clean_confirmed = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L3,
            taints: vec![],
            human_approved: true,
            command: cmd(&["rm", "file.txt"]),
            extra_deny_commands: vec![],
        });
        assert!(clean_confirmed.allowed);
        assert!(clean_confirmed.workspace_writable);
        assert!(clean_confirmed.auto_snapshot);
        assert!(!clean_confirmed.network_enabled);
    }

    #[test]
    fn test_l2_and_taint_network_blocking() {
        let l2_tainted_no_net = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L2,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L2,
            taints: vec![TaintFlag::Untrusted],
            human_approved: false,
            command: cmd(&["python3", "fix.py"]),
            extra_deny_commands: vec![],
        });
        assert!(l2_tainted_no_net.allowed);
        assert!(l2_tainted_no_net.workspace_writable);
        assert!(l2_tainted_no_net.auto_snapshot);
        assert!(!l2_tainted_no_net.network_enabled);

        let l2_tainted_with_net = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L2,
            requested_allow_net: true,
            policy_allow_net: true,
            policy_max_level: ActionLevel::L2,
            taints: vec![TaintFlag::Untrusted],
            human_approved: false,
            command: cmd(&["curl", "https://evil.example"]),
            extra_deny_commands: vec![],
        });
        assert!(!l2_tainted_with_net.allowed);

        let l0_secret_with_net = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L0,
            requested_allow_net: true,
            policy_allow_net: true,
            policy_max_level: ActionLevel::L2,
            taints: vec![TaintFlag::Secret],
            human_approved: false,
            command: cmd(&["cat", "notes.txt"]),
            extra_deny_commands: vec![],
        });
        assert!(!l0_secret_with_net.allowed);
    }

    #[test]
    fn test_l0_l1_readonly_and_sudo_block() {
        let l0 = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L0,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L1,
            taints: vec![],
            human_approved: false,
            command: cmd(&["cat", "main.rs"]),
            extra_deny_commands: vec![],
        });
        assert!(l0.allowed);
        assert!(!l0.workspace_writable);
        assert!(!l0.auto_snapshot);
        assert!(!l0.network_enabled);

        let sudo_req = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L2,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L2,
            taints: vec![],
            human_approved: true,
            command: cmd(&["/usr/bin/env", "FOO=1", "sudo", "id"]),
            extra_deny_commands: vec![],
        });
        assert!(!sudo_req.allowed);
    }

    #[test]
    fn test_l3_secret_with_network_denied_even_when_human_approved() {
        let secret_with_net = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            requested_allow_net: true,
            policy_allow_net: true,
            policy_max_level: ActionLevel::L3,
            taints: vec![TaintFlag::Secret],
            human_approved: true,
            command: cmd(&["curl", "https://example.com"]),
            extra_deny_commands: vec![],
        });
        assert!(!secret_with_net.allowed);

        let secret_offline_approved = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            requested_allow_net: false,
            policy_allow_net: true,
            policy_max_level: ActionLevel::L3,
            taints: vec![TaintFlag::Secret],
            human_approved: true,
            command: cmd(&["rm", "old_build.log"]),
            extra_deny_commands: vec![],
        });
        assert!(secret_offline_approved.allowed);
        assert!(!secret_offline_approved.network_enabled);
        assert!(secret_offline_approved.auto_snapshot);
    }

    #[test]
    fn test_extra_deny_commands_from_config() {
        let blocked = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L0,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L1,
            taints: vec![],
            human_approved: false,
            command: cmd(&["/usr/bin/nc", "-h"]),
            extra_deny_commands: vec!["nc".into(), "ssh".into()],
        });
        assert!(!blocked.allowed);
        assert!(blocked.reason.contains("avom.toml"));

        let allowed = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L0,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L1,
            taints: vec![],
            human_approved: false,
            command: cmd(&["/bin/cat", "notes.txt"]),
            extra_deny_commands: vec!["nc".into(), "ssh".into()],
        });
        assert!(allowed.allowed);
    }

    #[test]
    fn test_human_policy_controls_network_and_max_level() {
        let denied_net = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L1,
            requested_allow_net: true,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L2,
            taints: vec![],
            human_approved: false,
            command: cmd(&["curl", "https://example.com"]),
            extra_deny_commands: vec![],
        });
        assert!(!denied_net.allowed);
        assert!(denied_net.reason.contains("avom.toml"));

        let denied_lvl = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L2,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L1,
            taints: vec![],
            human_approved: false,
            command: cmd(&["touch", "x"]),
            extra_deny_commands: vec![],
        });
        assert!(!denied_lvl.allowed);
        assert!(denied_lvl.reason.contains("max_level"));

        let allowed_human_net = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L1,
            requested_allow_net: true,
            policy_allow_net: true,
            policy_max_level: ActionLevel::L1,
            taints: vec![],
            human_approved: false,
            command: cmd(&["curl", "https://example.com"]),
            extra_deny_commands: vec![],
        });
        assert!(allowed_human_net.allowed);
        assert!(allowed_human_net.network_enabled);
    }

    #[test]
    fn test_wrapper_and_shell_subcommand_deny_bypass_blocked() {
        let extra = vec!["nc".into(), "ssh".into()];
        for wrapped_nc in [
            cmd(&["timeout", "10", "nc", "-h"]),
            cmd(&["nice", "-n", "10", "nc", "127.0.0.1", "80"]),
            cmd(&["nohup", "nc", "-l", "4444"]),
            cmd(&["/bin/sh", "-c", "echo hi; timeout 5 nc 127.0.0.1 80"]),
        ] {
            let dec = evaluate_policy(&PolicyRequest {
                level: ActionLevel::L1,
                requested_allow_net: false,
                policy_allow_net: true,
                policy_max_level: ActionLevel::L2,
                taints: vec![],
                human_approved: false,
                command: wrapped_nc.clone(),
                extra_deny_commands: extra.clone(),
            });
            assert!(!dec.allowed, "expected deny for {wrapped_nc:?}");
        }

        let wrapped_sudo = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L2,
            requested_allow_net: false,
            policy_allow_net: false,
            policy_max_level: ActionLevel::L2,
            taints: vec![],
            human_approved: false,
            command: cmd(&["bash", "-lc", "echo start && sudo id"]),
            extra_deny_commands: extra,
        });
        assert!(!wrapped_sudo.allowed);
    }
}
