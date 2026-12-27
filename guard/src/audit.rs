use crate::sha256::sha256_hex;
#[cfg(unix)]
use std::fs::File;
use std::fs::{self, OpenOptions};
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::sync::{Mutex, MutexGuard, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

fn audit_process_mutex() -> &'static Mutex<()> {
    static LOCK: OnceLock<Mutex<()>> = OnceLock::new();
    LOCK.get_or_init(|| Mutex::new(()))
}

#[cfg(unix)]
mod flock_ffi {
    use std::ffi::c_int;
    pub const LOCK_EX: c_int = 2;
    pub const LOCK_UN: c_int = 8;
    extern "C" {
        pub fn flock(fd: c_int, operation: c_int) -> c_int;
    }
}

struct AuditLockGuard {
    _thread_guard: MutexGuard<'static, ()>,
    #[cfg(unix)]
    file: File,
}

impl AuditLockGuard {
    fn acquire(state_dir: &Path) -> io::Result<Self> {
        let guard = audit_process_mutex()
            .lock()
            .unwrap_or_else(|e| e.into_inner());
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            use std::os::unix::io::AsRawFd;
            let _ = fs::set_permissions(state_dir, fs::Permissions::from_mode(0o700));
            let lock_path = state_dir.join("audit.lock");
            let file = OpenOptions::new()
                .create(true)
                .read(true)
                .write(true)
                .open(&lock_path)?;
            let _ = fs::set_permissions(&lock_path, fs::Permissions::from_mode(0o600));
            if unsafe { flock_ffi::flock(file.as_raw_fd(), flock_ffi::LOCK_EX) } != 0 {
                return Err(io::Error::last_os_error());
            }
            return Ok(Self {
                _thread_guard: guard,
                file,
            });
        }
        #[cfg(not(unix))]
        {
            let _ = state_dir;
            Ok(Self {
                _thread_guard: guard,
            })
        }
    }
}

#[cfg(unix)]
impl Drop for AuditLockGuard {
    fn drop(&mut self) {
        use std::os::unix::io::AsRawFd;
        unsafe {
            flock_ffi::flock(self.file.as_raw_fd(), flock_ffi::LOCK_UN);
        }
    }
}

#[cfg(unix)]
fn set_mode_600(path: &Path) {
    use std::os::unix::fs::PermissionsExt;
    let _ = fs::set_permissions(path, fs::Permissions::from_mode(0o600));
}

#[cfg(not(unix))]
fn set_mode_600(_path: &Path) {}

pub const GENESIS_HASH: &str = "0000000000000000000000000000000000000000000000000000000000000000";

#[derive(Debug, Clone)]
pub struct AuditEntryInput {
    pub action: String,
    pub level: String,
    pub taints: Vec<String>,
    pub decision: String,
    pub reason: String,
    pub workspace: String,
    pub command: Vec<String>,
    pub snapshot_id: Option<String>,
    pub exit_code: Option<i32>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AuditEntry {
    pub seq: u64,
    pub timestamp_epoch_ms: u128,
    pub action: String,
    pub level: String,
    pub taints: Vec<String>,
    pub decision: String,
    pub reason: String,
    pub workspace: String,
    pub command: Vec<String>,
    pub snapshot_id: Option<String>,
    pub exit_code: Option<i32>,
    pub prev_hash: String,
    pub entry_hash: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct VerifyResult {
    pub valid: bool,
    pub total_entries: usize,
    pub failed_line: Option<usize>,
    pub message: String,
}

pub fn now_epoch_ms() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or(0)
}

pub fn audit_log_path(state_dir: &Path) -> PathBuf {
    state_dir.join("audit.jsonl")
}

pub fn audit_head_path(state_dir: &Path) -> PathBuf {
    state_dir.join("audit.head")
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct AuditHead {
    seq: u64,
    entry_hash: String,
    byte_len: u64,
    head_hash: String,
}

fn compute_head_hash(seq: u64, entry_hash: &str, byte_len: u64) -> String {
    sha256_hex(format!("seq={seq};entry_hash={entry_hash};byte_len={byte_len}").as_bytes())
}

fn serialize_head(head: &AuditHead) -> String {
    format!(
        "{{\"seq\":{},\"entry_hash\":{},\"byte_len\":{},\"head_hash\":{}}}",
        head.seq,
        escape_json(&head.entry_hash),
        head.byte_len,
        escape_json(&head.head_hash)
    )
}

fn parse_head(raw: &str) -> Result<AuditHead, String> {
    let mut p = JsonParser::new(raw.trim());
    p.expect_byte(b'{')?;
    let mut seq: Option<u64> = None;
    let mut entry_hash: Option<String> = None;
    let mut byte_len: Option<u64> = None;
    let mut head_hash: Option<String> = None;

    if p.peek() != Some(b'}') {
        loop {
            let key = p.parse_string()?;
            p.expect_byte(b':')?;
            let val = p.parse_value()?;
            match key.as_str() {
                "seq" => match val {
                    JsonVal::Num(n) => seq = Some(n.parse().map_err(|_| "invalid head seq".to_string())?),
                    _ => return Err("head seq must be number".into()),
                },
                "entry_hash" => match val {
                    JsonVal::Str(s) => entry_hash = Some(s),
                    _ => return Err("head entry_hash must be string".into()),
                },
                "byte_len" => match val {
                    JsonVal::Num(n) => byte_len = Some(n.parse().map_err(|_| "invalid head byte_len".to_string())?),
                    _ => return Err("head byte_len must be number".into()),
                },
                "head_hash" => match val {
                    JsonVal::Str(s) => head_hash = Some(s),
                    _ => return Err("head head_hash must be string".into()),
                },
                other => return Err(format!("unexpected head field '{other}'")),
            }
            match p.peek() {
                Some(b',') => p.pos += 1,
                Some(b'}') => {
                    p.pos += 1;
                    break;
                }
                _ => return Err("expected ',' or '}' in audit.head".into()),
            }
        }
    } else {
        p.pos += 1;
    }

    p.skip_ws();
    if p.pos != p.bytes.len() {
        return Err("trailing characters in audit.head".into());
    }

    let head = AuditHead {
        seq: seq.ok_or("missing seq in audit.head")?,
        entry_hash: entry_hash.ok_or("missing entry_hash in audit.head")?,
        byte_len: byte_len.ok_or("missing byte_len in audit.head")?,
        head_hash: head_hash.ok_or("missing head_hash in audit.head")?,
    };
    let expected = compute_head_hash(head.seq, &head.entry_hash, head.byte_len);
    if head.head_hash != expected {
        return Err("audit.head integrity digest mismatch".into());
    }
    Ok(head)
}

fn write_audit_head(state_dir: &Path, seq: u64, entry_hash: &str, byte_len: u64) -> io::Result<()> {
    let head = AuditHead {
        seq,
        entry_hash: entry_hash.to_string(),
        byte_len,
        head_hash: compute_head_hash(seq, entry_hash, byte_len),
    };
    let tmp = state_dir.join("audit.head.tmp");
    let dst = audit_head_path(state_dir);
    {
        let mut f = OpenOptions::new().create(true).write(true).truncate(true).open(&tmp)?;
        writeln!(f, "{}", serialize_head(&head))?;
        f.sync_data()?;
    }
    set_mode_600(&tmp);
    fs::rename(&tmp, &dst)?;
    set_mode_600(&dst);
    Ok(())
}

fn has_prior_snapshots(state_dir: &Path) -> bool {
    let snaps = state_dir.join("snapshots");
    if !snaps.exists() {
        return false;
    }
    fs::read_dir(&snaps)
        .map(|mut it| it.next().is_some())
        .unwrap_or(false)
}

fn escape_json(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn encode_str_array(items: &[String]) -> String {
    let mut out = String::from("[");
    for (i, item) in items.iter().enumerate() {
        if i > 0 {
            out.push(',');
        }
        out.push_str(&escape_json(item));
    }
    out.push(']');
    out
}

fn canonical_body(entry: &AuditEntry) -> String {
    let snap = match &entry.snapshot_id {
        Some(id) => escape_json(id),
        None => "null".to_string(),
    };
    let code = match entry.exit_code {
        Some(c) => c.to_string(),
        None => "null".to_string(),
    };
    format!(
        "\"seq\":{},\"timestamp_epoch_ms\":{},\"action\":{},\"level\":{},\"taints\":{},\"decision\":{},\"reason\":{},\"workspace\":{},\"command\":{},\"snapshot_id\":{},\"exit_code\":{},\"prev_hash\":{}",
        entry.seq,
        entry.timestamp_epoch_ms,
        escape_json(&entry.action),
        escape_json(&entry.level),
        encode_str_array(&entry.taints),
        escape_json(&entry.decision),
        escape_json(&entry.reason),
        escape_json(&entry.workspace),
        encode_str_array(&entry.command),
        snap,
        code,
        escape_json(&entry.prev_hash),
    )
}

fn compute_entry_hash(entry: &AuditEntry) -> String {
    let body = canonical_body(entry);
    sha256_hex(body.as_bytes())
}

fn serialize_entry(entry: &AuditEntry) -> String {
    format!(
        "{{{},{}}}",
        canonical_body(entry),
        format!("\"entry_hash\":{}", escape_json(&entry.entry_hash))
    )
}

pub fn append_entry(state_dir: &Path, input: AuditEntryInput) -> io::Result<AuditEntry> {
    append_entry_with_preverified(state_dir, input, false)
}

pub(crate) fn append_entry_with_preverified(
    state_dir: &Path,
    input: AuditEntryInput,
    allow_fresh_snapshot_init: bool,
) -> io::Result<AuditEntry> {
    fs::create_dir_all(state_dir)?;
    let _lock = AuditLockGuard::acquire(state_dir)?;
    let path = audit_log_path(state_dir);
    let head_path = audit_head_path(state_dir);

    if !(allow_fresh_snapshot_init && !path.exists() && !head_path.exists()) {
        let check = verify_chain(state_dir)?;
        if !check.valid {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                format!("Refusing to append to tampered/truncated audit log: {}", check.message),
            ));
        }
    }

    let (prev_seq, prev_hash) = if path.exists() {
        let content = fs::read_to_string(&path)?;
        let lines: Vec<&str> = content.lines().filter(|l| !l.trim().is_empty()).collect();
        if let Some(last) = lines.last() {
            let parsed = parse_entry(last).map_err(|e| {
                io::Error::new(
                    io::ErrorKind::InvalidData,
                    format!("Corrupted audit log tail: {e}"),
                )
            })?;
            (parsed.seq, parsed.entry_hash)
        } else {
            (0, GENESIS_HASH.to_string())
        }
    } else {
        (0, GENESIS_HASH.to_string())
    };

    let mut entry = AuditEntry {
        seq: prev_seq + 1,
        timestamp_epoch_ms: now_epoch_ms(),
        action: input.action,
        level: input.level,
        taints: input.taints,
        decision: input.decision,
        reason: input.reason,
        workspace: input.workspace,
        command: input.command,
        snapshot_id: input.snapshot_id,
        exit_code: input.exit_code,
        prev_hash,
        entry_hash: String::new(),
    };
    entry.entry_hash = compute_entry_hash(&entry);

    let line = serialize_entry(&entry);
    let mut f = OpenOptions::new().create(true).append(true).open(&path)?;
    writeln!(f, "{line}")?;
    f.sync_data()?;
    set_mode_600(&path);
    let byte_len = fs::metadata(&path)?.len();
    write_audit_head(state_dir, entry.seq, &entry.entry_hash, byte_len)?;
    Ok(entry)
}

pub fn verify_chain(state_dir: &Path) -> io::Result<VerifyResult> {
    let path = audit_log_path(state_dir);
    let head_path = audit_head_path(state_dir);

    let head_opt = if head_path.exists() {
        let raw_head = match fs::read_to_string(&head_path) {
            Ok(s) => s,
            Err(e) => {
                return Ok(VerifyResult {
                    valid: false,
                    total_entries: 0,
                    failed_line: None,
                    message: format!("Failed reading audit.head checkpoint: {e}"),
                });
            }
        };
        match parse_head(&raw_head) {
            Ok(h) => Some(h),
            Err(e) => {
                return Ok(VerifyResult {
                    valid: false,
                    total_entries: 0,
                    failed_line: None,
                    message: format!("Audit checkpoint audit.head tampered/corrupted: {e}"),
                });
            }
        }
    } else {
        None
    };

    if !path.exists() {
        if head_opt.is_some() {
            return Ok(VerifyResult {
                valid: false,
                total_entries: 0,
                failed_line: None,
                message: "Audit log audit.jsonl missing/deleted while audit.head checkpoint exists.".into(),
            });
        }
        if has_prior_snapshots(state_dir) {
            return Ok(VerifyResult {
                valid: false,
                total_entries: 0,
                failed_line: None,
                message: "Audit log audit.jsonl missing/deleted while guard snapshot state exists.".into(),
            });
        }
        return Ok(VerifyResult {
            valid: true,
            total_entries: 0,
            failed_line: None,
            message: "Audit log is empty (no entries yet).".into(),
        });
    }

    let raw = fs::read(&path)?;
    if raw.is_empty() {
        return Ok(VerifyResult {
            valid: false,
            total_entries: 0,
            failed_line: None,
            message: "Audit log audit.jsonl is empty (0 bytes) — wipe/truncation detected.".into(),
        });
    }
    let content = match String::from_utf8(raw.clone()) {
        Ok(s) => s,
        Err(e) => {
            return Ok(VerifyResult {
                valid: false,
                total_entries: 0,
                failed_line: None,
                message: format!("Audit log contains non-UTF-8 bytes (possible truncation): {e}"),
            });
        }
    };

    let mut expected_seq = 1u64;
    let mut expected_prev_hash = GENESIS_HASH.to_string();
    let mut total = 0usize;
    let mut last_seq = 0u64;
    let mut last_hash = GENESIS_HASH.to_string();

    for (idx, raw_line) in content.lines().enumerate() {
        let line_no = idx + 1;
        if raw_line.trim().is_empty() {
            continue;
        }
        total += 1;
        let entry = match parse_entry(raw_line) {
            Ok(e) => e,
            Err(err) => {
                return Ok(VerifyResult {
                    valid: false,
                    total_entries: total,
                    failed_line: Some(line_no),
                    message: format!("Malformed JSON at line {line_no}: {err}"),
                });
            }
        };

        if entry.seq != expected_seq {
            return Ok(VerifyResult {
                valid: false,
                total_entries: total,
                failed_line: Some(line_no),
                message: format!(
                    "Sequence mismatch at line {line_no}: expected seq {expected_seq}, got {}",
                    entry.seq
                ),
            });
        }
        if entry.prev_hash != expected_prev_hash {
            return Ok(VerifyResult {
                valid: false,
                total_entries: total,
                failed_line: Some(line_no),
                message: format!(
                    "Chain broken at line {line_no}: prev_hash mismatch (possible deletion/reordering)."
                ),
            });
        }

        let recomputed = compute_entry_hash(&entry);
        if entry.entry_hash != recomputed {
            return Ok(VerifyResult {
                valid: false,
                total_entries: total,
                failed_line: Some(line_no),
                message: format!(
                    "Hash tamper detected at line {line_no}: stored {} != computed {}",
                    entry.entry_hash, recomputed
                ),
            });
        }

        last_seq = entry.seq;
        last_hash = entry.entry_hash.clone();
        expected_seq += 1;
        expected_prev_hash = entry.entry_hash;
    }

    if total == 0 {
        return Ok(VerifyResult {
            valid: false,
            total_entries: 0,
            failed_line: None,
            message: "Audit log audit.jsonl contains no valid entries — wipe/truncation detected.".into(),
        });
    }

    match head_opt {
        Some(head) => {
            if last_seq != head.seq || last_hash != head.entry_hash || (raw.len() as u64) != head.byte_len {
                return Ok(VerifyResult {
                    valid: false,
                    total_entries: total,
                    failed_line: Some(total),
                    message: format!(
                        "Audit log truncated or modified relative to audit.head checkpoint (expected seq={} bytes={}, got seq={} bytes={}).",
                        head.seq,
                        head.byte_len,
                        last_seq,
                        raw.len()
                    ),
                });
            }
        }
        None => {
            return Ok(VerifyResult {
                valid: false,
                total_entries: total,
                failed_line: None,
                message: "Audit checkpoint audit.head missing while audit.jsonl has entries — possible truncation tampering.".into(),
            });
        }
    }

    Ok(VerifyResult {
        valid: true,
        total_entries: total,
        failed_line: None,
        message: format!("Audit chain VALID ({total} entries verified)."),
    })
}

pub fn list_entries(state_dir: &Path, limit: Option<usize>) -> io::Result<Vec<AuditEntry>> {
    let path = audit_log_path(state_dir);
    if !path.exists() {
        return Ok(Vec::new());
    }
    let content = fs::read_to_string(&path)?;
    let mut entries = Vec::new();
    for (idx, line) in content.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }
        let parsed = parse_entry(line).map_err(|e| {
            io::Error::new(
                io::ErrorKind::InvalidData,
                format!("Parse error at line {}: {e}", idx + 1),
            )
        })?;
        entries.push(parsed);
    }
    if let Some(max) = limit {
        if entries.len() > max {
            let start = entries.len() - max;
            return Ok(entries.split_off(start));
        }
    }
    Ok(entries)
}

// --- Minimal strict recursive-descent JSON parser for AuditEntry ---

struct JsonParser<'a> {
    bytes: &'a [u8],
    pos: usize,
}

enum JsonVal {
    Null,
    Str(String),
    Num(String),
    Arr(Vec<JsonVal>),
}

impl<'a> JsonParser<'a> {
    fn new(input: &'a str) -> Self {
        Self {
            bytes: input.as_bytes(),
            pos: 0,
        }
    }

    fn skip_ws(&mut self) {
        while self.pos < self.bytes.len() && self.bytes[self.pos].is_ascii_whitespace() {
            self.pos += 1;
        }
    }

    fn peek(&mut self) -> Option<u8> {
        self.skip_ws();
        self.bytes.get(self.pos).copied()
    }

    fn expect_byte(&mut self, expected: u8) -> Result<(), String> {
        self.skip_ws();
        if self.bytes.get(self.pos).copied() == Some(expected) {
            self.pos += 1;
            Ok(())
        } else {
            Err(format!(
                "expected '{}' at byte {}",
                expected as char, self.pos
            ))
        }
    }

    fn parse_string(&mut self) -> Result<String, String> {
        self.expect_byte(b'"')?;
        let mut out = String::new();
        while self.pos < self.bytes.len() {
            let b = self.bytes[self.pos];
            self.pos += 1;
            if b == b'"' {
                return Ok(out);
            }
            if b == b'\\' {
                if self.pos >= self.bytes.len() {
                    return Err("unterminated escape".into());
                }
                let esc = self.bytes[self.pos];
                self.pos += 1;
                match esc {
                    b'"' => out.push('"'),
                    b'\\' => out.push('\\'),
                    b'/' => out.push('/'),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    b'u' => {
                        if self.pos + 4 > self.bytes.len() {
                            return Err("truncated \\u escape".into());
                        }
                        let hex = std::str::from_utf8(&self.bytes[self.pos..self.pos + 4])
                            .map_err(|_| "invalid utf8 in \\u".to_string())?;
                        let code = u32::from_str_radix(hex, 16)
                            .map_err(|_| "invalid hex in \\u".to_string())?;
                        let ch = char::from_u32(code)
                            .ok_or_else(|| "invalid unicode scalar".to_string())?;
                        out.push(ch);
                        self.pos += 4;
                    }
                    other => return Err(format!("unknown escape \\{}", other as char)),
                }
            } else {
                // Decode full UTF-8 character starting at self.pos - 1
                let start = self.pos - 1;
                let rest = std::str::from_utf8(&self.bytes[start..])
                    .map_err(|_| "invalid UTF-8 in JSON string".to_string())?;
                let ch = rest.chars().next().ok_or("unexpected EOF")?;
                out.push(ch);
                self.pos = start + ch.len_utf8();
            }
        }
        Err("unterminated string".into())
    }

    fn parse_number(&mut self) -> Result<String, String> {
        self.skip_ws();
        let start = self.pos;
        if self.bytes.get(self.pos) == Some(&b'-') {
            self.pos += 1;
        }
        let digit_start = self.pos;
        while self.pos < self.bytes.len() && self.bytes[self.pos].is_ascii_digit() {
            self.pos += 1;
        }
        if self.pos == digit_start {
            return Err(format!("invalid number at byte {start}"));
        }
        Ok(std::str::from_utf8(&self.bytes[start..self.pos])
            .unwrap()
            .to_string())
    }

    fn parse_value(&mut self) -> Result<JsonVal, String> {
        match self.peek() {
            Some(b'"') => Ok(JsonVal::Str(self.parse_string()?)),
            Some(b'[') => {
                self.pos += 1;
                let mut arr = Vec::new();
                if self.peek() == Some(b']') {
                    self.pos += 1;
                    return Ok(JsonVal::Arr(arr));
                }
                loop {
                    arr.push(self.parse_value()?);
                    match self.peek() {
                        Some(b',') => self.pos += 1,
                        Some(b']') => {
                            self.pos += 1;
                            break;
                        }
                        _ => return Err("expected ',' or ']' in array".into()),
                    }
                }
                Ok(JsonVal::Arr(arr))
            }
            Some(b'n') => {
                if self.bytes[self.pos..].starts_with(b"null") {
                    self.pos += 4;
                    Ok(JsonVal::Null)
                } else {
                    Err("invalid literal".into())
                }
            }
            Some(b'-') | Some(b'0'..=b'9') => Ok(JsonVal::Num(self.parse_number()?)),
            _ => Err(format!("unexpected token at byte {}", self.pos)),
        }
    }
}

fn parse_entry(line: &str) -> Result<AuditEntry, String> {
    let mut p = JsonParser::new(line);
    p.expect_byte(b'{')?;

    let mut seq: Option<u64> = None;
    let mut ts: Option<u128> = None;
    let mut action: Option<String> = None;
    let mut level: Option<String> = None;
    let mut taints: Option<Vec<String>> = None;
    let mut decision: Option<String> = None;
    let mut reason: Option<String> = None;
    let mut workspace: Option<String> = None;
    let mut command: Option<Vec<String>> = None;
    let mut snapshot_id: Option<Option<String>> = None;
    let mut exit_code: Option<Option<i32>> = None;
    let mut prev_hash: Option<String> = None;
    let mut entry_hash: Option<String> = None;

    if p.peek() != Some(b'}') {
        loop {
            let key = p.parse_string()?;
            p.expect_byte(b':')?;
            let val = p.parse_value()?;
            match key.as_str() {
                "seq" => match val {
                    JsonVal::Num(n) => {
                        seq = Some(n.parse().map_err(|_| "invalid seq".to_string())?)
                    }
                    _ => return Err("seq must be number".into()),
                },
                "timestamp_epoch_ms" => match val {
                    JsonVal::Num(n) => {
                        ts = Some(n.parse().map_err(|_| "invalid timestamp".to_string())?)
                    }
                    _ => return Err("timestamp_epoch_ms must be number".into()),
                },
                "action" => match val {
                    JsonVal::Str(s) => action = Some(s),
                    _ => return Err("action must be string".into()),
                },
                "level" => match val {
                    JsonVal::Str(s) => level = Some(s),
                    _ => return Err("level must be string".into()),
                },
                "taints" => match val {
                    JsonVal::Arr(arr) => {
                        let mut v = Vec::with_capacity(arr.len());
                        for el in arr {
                            match el {
                                JsonVal::Str(s) => v.push(s),
                                _ => return Err("taint element must be string".into()),
                            }
                        }
                        taints = Some(v);
                    }
                    _ => return Err("taints must be array".into()),
                },
                "decision" => match val {
                    JsonVal::Str(s) => decision = Some(s),
                    _ => return Err("decision must be string".into()),
                },
                "reason" => match val {
                    JsonVal::Str(s) => reason = Some(s),
                    _ => return Err("reason must be string".into()),
                },
                "workspace" => match val {
                    JsonVal::Str(s) => workspace = Some(s),
                    _ => return Err("workspace must be string".into()),
                },
                "command" => match val {
                    JsonVal::Arr(arr) => {
                        let mut v = Vec::with_capacity(arr.len());
                        for el in arr {
                            match el {
                                JsonVal::Str(s) => v.push(s),
                                _ => return Err("command element must be string".into()),
                            }
                        }
                        command = Some(v);
                    }
                    _ => return Err("command must be array".into()),
                },
                "snapshot_id" => match val {
                    JsonVal::Null => snapshot_id = Some(None),
                    JsonVal::Str(s) => snapshot_id = Some(Some(s)),
                    _ => return Err("snapshot_id must be string or null".into()),
                },
                "exit_code" => match val {
                    JsonVal::Null => exit_code = Some(None),
                    JsonVal::Num(n) => {
                        let c: i32 = n.parse().map_err(|_| "invalid exit_code".to_string())?;
                        exit_code = Some(Some(c));
                    }
                    _ => return Err("exit_code must be integer or null".into()),
                },
                "prev_hash" => match val {
                    JsonVal::Str(s) => prev_hash = Some(s),
                    _ => return Err("prev_hash must be string".into()),
                },
                "entry_hash" => match val {
                    JsonVal::Str(s) => entry_hash = Some(s),
                    _ => return Err("entry_hash must be string".into()),
                },
                other => return Err(format!("unexpected field '{other}'")),
            }

            match p.peek() {
                Some(b',') => p.pos += 1,
                Some(b'}') => {
                    p.pos += 1;
                    break;
                }
                _ => return Err("expected ',' or '}' in object".into()),
            }
        }
    } else {
        p.pos += 1;
    }

    p.skip_ws();
    if p.pos != p.bytes.len() {
        return Err("trailing characters after JSON object".into());
    }

    Ok(AuditEntry {
        seq: seq.ok_or("missing seq")?,
        timestamp_epoch_ms: ts.ok_or("missing timestamp_epoch_ms")?,
        action: action.ok_or("missing action")?,
        level: level.ok_or("missing level")?,
        taints: taints.ok_or("missing taints")?,
        decision: decision.ok_or("missing decision")?,
        reason: reason.ok_or("missing reason")?,
        workspace: workspace.ok_or("missing workspace")?,
        command: command.ok_or("missing command")?,
        snapshot_id: snapshot_id.ok_or("missing snapshot_id")?,
        exit_code: exit_code.ok_or("missing exit_code")?,
        prev_hash: prev_hash.ok_or("missing prev_hash")?,
        entry_hash: entry_hash.ok_or("missing entry_hash")?,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample_input(reason: &str) -> AuditEntryInput {
        AuditEntryInput {
            action: "run".into(),
            level: "L2".into(),
            taints: vec!["UNTRUSTED".into()],
            decision: "ALLOW".into(),
            reason: reason.into(),
            workspace: "/tmp/ws".into(),
            command: vec!["python3".into(), "-c".into(), "print(\"hi\")".into()],
            snapshot_id: Some("snap-1-0001".into()),
            exit_code: Some(0),
        }
    }

    #[test]
    fn test_audit_chain_and_tamper_detection() {
        let dir = std::env::temp_dir().join(format!("avom_audit_test_{}", now_epoch_ms()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();

        append_entry(&dir, sample_input("first")).unwrap();
        append_entry(&dir, sample_input("second")).unwrap();
        append_entry(&dir, sample_input("third")).unwrap();

        let res = verify_chain(&dir).unwrap();
        assert!(res.valid, "{}", res.message);
        assert_eq!(res.total_entries, 3);

        // Tamper line 2
        let path = audit_log_path(&dir);
        let original = fs::read_to_string(&path).unwrap();
        let lines: Vec<String> = original.lines().map(|l| l.to_string()).collect();
        let mut tampered_lines = lines.clone();
        tampered_lines[1] = tampered_lines[1].replacen("\"second\"", "\"hacked\"", 1);
        fs::write(&path, tampered_lines.join("\n") + "\n").unwrap();

        let bad = verify_chain(&dir).unwrap();
        assert!(!bad.valid);
        assert_eq!(bad.failed_line, Some(2));

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn test_detects_audit_truncation_emptying_and_deletion() {
        let dir = std::env::temp_dir().join(format!("avom_audit_trunc_{}", now_epoch_ms()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();

        append_entry(&dir, sample_input("one")).unwrap();
        append_entry(&dir, sample_input("two")).unwrap();
        assert!(verify_chain(&dir).unwrap().valid);

        let path = audit_log_path(&dir);
        let original = fs::read_to_string(&path).unwrap();
        let lines: Vec<String> = original.lines().map(|l| l.to_string()).collect();

        // 1. Suffix truncation (remove last line)
        fs::write(&path, format!("{}\n", lines[0])).unwrap();
        assert!(!verify_chain(&dir).unwrap().valid);
        assert!(append_entry(&dir, sample_input("blocked")).is_err());

        // Restore valid 2-line state via fresh subtest dir
        let dir_empty = dir.join("empty_case");
        fs::create_dir_all(&dir_empty).unwrap();
        append_entry(&dir_empty, sample_input("one")).unwrap();
        fs::write(audit_log_path(&dir_empty), "").unwrap();
        assert!(!verify_chain(&dir_empty).unwrap().valid);
        assert!(append_entry(&dir_empty, sample_input("blocked")).is_err());

        // 3. Delete audit.jsonl while audit.head exists
        let dir_del = dir.join("del_case");
        fs::create_dir_all(&dir_del).unwrap();
        append_entry(&dir_del, sample_input("one")).unwrap();
        fs::remove_file(audit_log_path(&dir_del)).unwrap();
        assert!(!verify_chain(&dir_del).unwrap().valid);

        // 4. Delete audit.head while audit.jsonl exists
        let dir_nohead = dir.join("nohead_case");
        fs::create_dir_all(&dir_nohead).unwrap();
        append_entry(&dir_nohead, sample_input("one")).unwrap();
        fs::remove_file(audit_head_path(&dir_nohead)).unwrap();
        assert!(!verify_chain(&dir_nohead).unwrap().valid);

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn test_concurrent_audit_appends_preserve_valid_chain() {
        let dir = std::env::temp_dir().join(format!("avom_audit_conc_{}", now_epoch_ms()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();

        let mut handles = Vec::new();
        for idx in 0..8usize {
            let d = dir.clone();
            handles.push(std::thread::spawn(move || {
                append_entry(&d, sample_input(&format!("worker-{idx}"))).unwrap();
            }));
        }
        for h in handles {
            h.join().unwrap();
        }

        let res = verify_chain(&dir).unwrap();
        assert!(res.valid, "{}", res.message);
        assert_eq!(res.total_entries, 8);

        let _ = fs::remove_dir_all(&dir);
    }
}
