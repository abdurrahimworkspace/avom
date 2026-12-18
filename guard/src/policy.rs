use std::fmt;
use std::path::Path;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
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
    pub allow_net: bool,
    pub taints: Vec<TaintFlag>,
    pub human_approved: bool,
    pub command: Vec<String>,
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

fn is_escalation_binary(cmd: &[String]) -> bool {
    let mut idx = 0;
    while idx < cmd.len() {
        let base = Path::new(&cmd[idx])
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or(&cmd[idx]);
        if base == "env" {
            idx += 1;
            while idx < cmd.len() && (cmd[idx].starts_with('-') || cmd[idx].contains('=')) {
                idx += 1;
            }
            continue;
        }
        return matches!(base, "sudo" | "su" | "pkexec" | "doas");
    }
    false
}

/// Deterministic security policy evaluation. Cannot be overridden by prompts or agents.
pub fn evaluate_policy(req: &PolicyRequest) -> PolicyDecision {
    if req.command.is_empty() {
        return deny("Empty command rejected by Policy Engine.");
    }

    if is_escalation_binary(&req.command) {
        return deny("Privilege escalation utilities (sudo/su/pkexec/doas) are forbidden under AVOM Guard.");
    }

    let has_untrusted = req.taints.contains(&TaintFlag::Untrusted);
    let has_secret = req.taints.contains(&TaintFlag::Secret);
    let is_tainted = has_untrusted || has_secret;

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
            if req.allow_net && has_secret {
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
                network_enabled: req.allow_net,
                auto_snapshot: true,
                reason: "L3 approved with explicit human confirmation and pre-execution auto-snapshot.".into(),
            }
        }
        ActionLevel::L2 => {
            if req.allow_net && is_tainted {
                return deny(
                    "Network access (--allow-net) denied for tainted session (UNTRUSTED/SECRET) to prevent data exfiltration.",
                );
            }
            PolicyDecision {
                allowed: true,
                workspace_writable: true,
                network_enabled: req.allow_net,
                auto_snapshot: true,
                reason: if is_tainted {
                    "L2 allowed inside sandbox with pre-execution auto-snapshot (network forced OFF due to taint).".into()
                } else {
                    "L2 allowed inside sandbox with pre-execution auto-snapshot.".into()
                },
            }
        }
        ActionLevel::L0 | ActionLevel::L1 => {
            if req.allow_net && is_tainted {
                return deny(
                    "Network access (--allow-net) denied for tainted session (UNTRUSTED/SECRET) to prevent data exfiltration.",
                );
            }
            PolicyDecision {
                allowed: true,
                workspace_writable: false,
                network_enabled: req.allow_net,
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
            allow_net: false,
            taints: vec![],
            human_approved: true,
            command: cmd(&["sh", "-c", "echo hi"]),
        });
        assert!(!dec.allowed);
    }

    #[test]
    fn test_l3_rules() {
        let no_confirm = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            allow_net: false,
            taints: vec![],
            human_approved: false,
            command: cmd(&["rm", "file.txt"]),
        });
        assert!(!no_confirm.allowed);

        let untrusted_with_confirm = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            allow_net: false,
            taints: vec![TaintFlag::Untrusted],
            human_approved: true,
            command: cmd(&["rm", "file.txt"]),
        });
        assert!(!untrusted_with_confirm.allowed);

        let clean_confirmed = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            allow_net: false,
            taints: vec![],
            human_approved: true,
            command: cmd(&["rm", "file.txt"]),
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
            allow_net: false,
            taints: vec![TaintFlag::Untrusted],
            human_approved: false,
            command: cmd(&["python3", "fix.py"]),
        });
        assert!(l2_tainted_no_net.allowed);
        assert!(l2_tainted_no_net.workspace_writable);
        assert!(l2_tainted_no_net.auto_snapshot);
        assert!(!l2_tainted_no_net.network_enabled);

        let l2_tainted_with_net = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L2,
            allow_net: true,
            taints: vec![TaintFlag::Untrusted],
            human_approved: false,
            command: cmd(&["curl", "https://evil.example"]),
        });
        assert!(!l2_tainted_with_net.allowed);

        let l0_secret_with_net = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L0,
            allow_net: true,
            taints: vec![TaintFlag::Secret],
            human_approved: false,
            command: cmd(&["cat", "notes.txt"]),
        });
        assert!(!l0_secret_with_net.allowed);
    }

    #[test]
    fn test_l0_l1_readonly_and_sudo_block() {
        let l0 = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L0,
            allow_net: false,
            taints: vec![],
            human_approved: false,
            command: cmd(&["cat", "main.rs"]),
        });
        assert!(l0.allowed);
        assert!(!l0.workspace_writable);
        assert!(!l0.auto_snapshot);
        assert!(!l0.network_enabled);

        let sudo_req = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L2,
            allow_net: false,
            taints: vec![],
            human_approved: true,
            command: cmd(&["/usr/bin/env", "FOO=1", "sudo", "id"]),
        });
        assert!(!sudo_req.allowed);
    }

    #[test]
    fn test_l3_secret_with_network_denied_even_when_human_approved() {
        let secret_with_net = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            allow_net: true,
            taints: vec![TaintFlag::Secret],
            human_approved: true,
            command: cmd(&["curl", "https://example.com"]),
        });
        assert!(!secret_with_net.allowed);

        let secret_offline_approved = evaluate_policy(&PolicyRequest {
            level: ActionLevel::L3,
            allow_net: false,
            taints: vec![TaintFlag::Secret],
            human_approved: true,
            command: cmd(&["rm", "old_build.log"]),
        });
        assert!(secret_offline_approved.allowed);
        assert!(!secret_offline_approved.network_enabled);
        assert!(secret_offline_approved.auto_snapshot);
    }
}
