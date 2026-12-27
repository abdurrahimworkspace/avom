use crate::audit::now_epoch_ms;
use crate::sha256::{sha256_file, sha256_hex};
use std::collections::HashSet;
use std::fs::{self, File};
use std::io::{self, Write};
use std::path::{Component, Path, PathBuf};

#[derive(Debug, Clone)]
pub struct SnapshotInfo {
    pub id: String,
    pub created_epoch_ms: u128,
    pub label: String,
    pub file_count: usize,
    pub dir_count: usize,
    pub symlink_count: usize,
}

#[derive(Debug, Clone)]
pub struct RollbackReport {
    pub snapshot_id: String,
    pub restored_files: usize,
    pub removed_extra_files: usize,
    pub unchanged_files: usize,
}

#[derive(Debug, Clone)]
enum EntryKind {
    Dir,
    File { sha256: String, mode: u32 },
    Symlink { target: String },
}

#[derive(Debug, Clone)]
struct ManifestEntry {
    rel_path: String,
    kind: EntryKind,
}

fn blobs_dir(state_dir: &Path) -> PathBuf {
    state_dir.join("snapshots").join("blobs")
}

fn manifests_dir(state_dir: &Path) -> PathBuf {
    state_dir.join("snapshots").join("manifests")
}

fn pct_encode(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for b in s.as_bytes() {
        match *b {
            b'%' | b'|' | b'\n' | b'\r' | 0 => {
                out.push_str(&format!("%{:02X}", b));
            }
            _ => out.push(*b as char),
        }
    }
    out
}

fn pct_decode(s: &str) -> Result<String, String> {
    let bytes = s.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' {
            if i + 2 >= bytes.len() {
                return Err("truncated percent escape".into());
            }
            let hex = std::str::from_utf8(&bytes[i + 1..i + 3])
                .map_err(|_| "invalid hex escape".to_string())?;
            let val = u8::from_str_radix(hex, 16)
                .map_err(|_| "invalid hex digit in escape".to_string())?;
            out.push(val);
            i += 3;
        } else {
            out.push(bytes[i]);
            i += 1;
        }
    }
    String::from_utf8(out).map_err(|_| "invalid UTF-8 in decoded path".into())
}

fn normalize_rel_path(rel: &Path) -> io::Result<String> {
    let mut parts = Vec::new();
    for comp in rel.components() {
        match comp {
            Component::Normal(os) => {
                let s = os.to_str().ok_or_else(|| {
                    io::Error::new(io::ErrorKind::InvalidData, "Non-UTF8 path inside workspace")
                })?;
                parts.push(s.to_string());
            }
            Component::CurDir => {}
            _ => {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidInput,
                    "Unsafe path component in workspace traversal",
                ));
            }
        }
    }
    Ok(parts.join("/"))
}

fn rel_to_pathbuf(workspace: &Path, rel: &str) -> io::Result<PathBuf> {
    if rel.is_empty() {
        return Err(io::Error::new(io::ErrorKind::InvalidInput, "Empty relative path"));
    }
    let mut p = workspace.to_path_buf();
    for part in rel.split('/') {
        if part.is_empty() || part == "." || part == ".." || part.contains('\\') {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                format!("Unsafe relative path in manifest: {rel}"),
            ));
        }
        p.push(part);
    }
    Ok(p)
}

#[cfg(unix)]
fn file_mode(meta: &fs::Metadata) -> u32 {
    use std::os::unix::fs::PermissionsExt;
    meta.permissions().mode() & 0o7777
}

#[cfg(not(unix))]
fn file_mode(_meta: &fs::Metadata) -> u32 {
    0o644
}

#[cfg(unix)]
fn set_file_mode(path: &Path, mode: u32) -> io::Result<()> {
    use std::os::unix::fs::PermissionsExt;
    fs::set_permissions(path, fs::Permissions::from_mode(mode))
}

#[cfg(not(unix))]
fn set_file_mode(_path: &Path, _mode: u32) -> io::Result<()> {
    Ok(())
}

fn next_snapshot_seq(manifests: &Path) -> io::Result<u64> {
    let mut max_seq = 0u64;
    if manifests.exists() {
        for entry in fs::read_dir(manifests)? {
            let entry = entry?;
            let name = entry.file_name();
            let s = name.to_string_lossy();
            if let Some(stem) = s.strip_suffix(".manifest") {
                if let Some((_, seq_str)) = stem.rsplit_once('-') {
                    if let Ok(seq) = seq_str.parse::<u64>() {
                        if seq > max_seq {
                            max_seq = seq;
                        }
                    }
                }
            }
        }
    }
    Ok(max_seq + 1)
}

const DEFAULT_IGNORE_NAMES: &[&str] = &[
    ".avom-guard",
    ".git",
    "target",
    "node_modules",
    "__pycache__",
];

#[derive(Debug, Clone)]
struct IgnoreRules {
    patterns: Vec<String>,
}

impl IgnoreRules {
    /// Load ignore patterns strictly from human-controlled state_dir/avomignore.
    /// Never honors in-workspace .avomignore files so sandboxed AI cannot hide malware from rollback.
    fn from_state_dir(state_dir: &Path) -> Self {
        let mut patterns: Vec<String> = DEFAULT_IGNORE_NAMES
            .iter()
            .map(|s| (*s).to_string())
            .collect();

        let ignore_file = state_dir.join("avomignore");
        if let Ok(raw) = fs::read_to_string(&ignore_file) {
            for line in raw.lines() {
                let mut trimmed = line.trim();
                if trimmed.is_empty() || trimmed.starts_with('#') {
                    continue;
                }
                if let Some(stripped) = trimmed.strip_prefix("./") {
                    trimmed = stripped;
                }
                trimmed = trimmed.trim_matches('/');
                if trimmed.is_empty() || trimmed == ".avomignore" || trimmed == "avomignore" {
                    continue;
                }
                if !patterns.iter().any(|p| p == trimmed) {
                    patterns.push(trimmed.to_string());
                }
            }
        }
        Self { patterns }
    }

    fn matches(&self, rel_path: &str, file_name: Option<&str>) -> bool {
        for pat in &self.patterns {
            if let Some(suffix) = pat.strip_prefix("*.") {
                let ext = format!(".{suffix}");
                if rel_path.ends_with(&ext) {
                    return true;
                }
                if let Some(name) = file_name {
                    if name.ends_with(&ext) {
                        return true;
                    }
                }
                continue;
            }
            if !pat.contains('/') {
                if let Some(name) = file_name {
                    if name == pat {
                        return true;
                    }
                }
            }
            if rel_path == pat || rel_path.starts_with(&format!("{pat}/")) {
                return true;
            }
        }
        false
    }
}

fn walk_workspace(
    root: &Path,
    cur: &Path,
    entries: &mut Vec<ManifestEntry>,
    blobs: &Path,
    ignore: &IgnoreRules,
) -> io::Result<()> {
    let mut children: Vec<PathBuf> = fs::read_dir(cur)?
        .map(|r| r.map(|e| e.path()))
        .collect::<Result<Vec<_>, _>>()?;
    children.sort();

    for path in children {
        let name_opt = path.file_name().and_then(|s| s.to_str());
        let meta = fs::symlink_metadata(&path)?;
        let rel_raw = path.strip_prefix(root).map_err(|e| {
            io::Error::new(io::ErrorKind::Other, format!("strip_prefix failed: {e}"))
        })?;
        let rel_path = normalize_rel_path(rel_raw)?;
        if ignore.matches(&rel_path, name_opt) {
            continue;
        }
        let ft = meta.file_type();

        if ft.is_symlink() {
            let target = fs::read_link(&path)?;
            let target_str = target.to_str().ok_or_else(|| {
                io::Error::new(io::ErrorKind::InvalidData, "Non-UTF8 symlink target")
            })?;
            entries.push(ManifestEntry {
                rel_path,
                kind: EntryKind::Symlink {
                    target: target_str.to_string(),
                },
            });
        } else if ft.is_dir() {
            entries.push(ManifestEntry {
                rel_path,
                kind: EntryKind::Dir,
            });
            walk_workspace(root, &path, entries, blobs, ignore)?;
        } else if ft.is_file() {
            let bytes = fs::read(&path)?;
            let digest = sha256_hex(&bytes);
            let blob_path = blobs.join(&digest);
            if !blob_path.exists() {
                let tmp_blob = blobs.join(format!("{digest}.tmp.{}", now_epoch_ms()));
                fs::write(&tmp_blob, &bytes)?;
                fs::rename(&tmp_blob, &blob_path)?;
            }
            entries.push(ManifestEntry {
                rel_path,
                kind: EntryKind::File {
                    sha256: digest,
                    mode: file_mode(&meta),
                },
            });
        }
    }
    Ok(())
}

pub fn create_snapshot(
    workspace: &Path,
    state_dir: &Path,
    label: &str,
) -> io::Result<SnapshotInfo> {
    let blobs = blobs_dir(state_dir);
    let manifests = manifests_dir(state_dir);
    fs::create_dir_all(&blobs)?;
    fs::create_dir_all(&manifests)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(state_dir, fs::Permissions::from_mode(0o700));
        let _ = fs::set_permissions(state_dir.join("snapshots"), fs::Permissions::from_mode(0o700));
        let _ = fs::set_permissions(&blobs, fs::Permissions::from_mode(0o700));
        let _ = fs::set_permissions(&manifests, fs::Permissions::from_mode(0o700));
    }

    let created_ms = now_epoch_ms();
    let seq = next_snapshot_seq(&manifests)?;
    let snap_id = format!("snap-{created_ms:016}-{seq:04}");

    let ignore = IgnoreRules::from_state_dir(state_dir);
    let mut entries = Vec::new();
    walk_workspace(workspace, workspace, &mut entries, &blobs, &ignore)?;

    let mut file_count = 0;
    let mut dir_count = 0;
    let mut symlink_count = 0;

    let mut content = String::new();
    content.push_str("#AVOM_SNAPSHOT_V1\n");
    content.push_str(&format!("id={snap_id}\n"));
    content.push_str(&format!("created_epoch_ms={created_ms}\n"));
    content.push_str(&format!("label={}\n", pct_encode(label)));

    for e in &entries {
        match &e.kind {
            EntryKind::Dir => {
                dir_count += 1;
                content.push_str(&format!("D|{}\n", pct_encode(&e.rel_path)));
            }
            EntryKind::File { sha256, mode } => {
                file_count += 1;
                content.push_str(&format!(
                    "F|{sha256}|{mode:o}|{}\n",
                    pct_encode(&e.rel_path)
                ));
            }
            EntryKind::Symlink { target } => {
                symlink_count += 1;
                content.push_str(&format!(
                    "S|{}|{}\n",
                    pct_encode(target),
                    pct_encode(&e.rel_path)
                ));
            }
        }
    }

    let manifest_path = manifests.join(format!("{snap_id}.manifest"));
    let tmp_path = manifests.join(format!("{snap_id}.manifest.tmp"));
    {
        let mut f = File::create(&tmp_path)?;
        f.write_all(content.as_bytes())?;
        f.sync_data()?;
    }
    fs::rename(&tmp_path, &manifest_path)?;

    Ok(SnapshotInfo {
        id: snap_id,
        created_epoch_ms: created_ms,
        label: label.to_string(),
        file_count,
        dir_count,
        symlink_count,
    })
}

fn parse_manifest(path: &Path) -> io::Result<(SnapshotInfo, Vec<ManifestEntry>)> {
    let raw = fs::read_to_string(path)?;
    let mut lines = raw.lines();
    let header = lines.next().unwrap_or("");
    if header != "#AVOM_SNAPSHOT_V1" {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            format!("Invalid manifest header in {}", path.display()),
        ));
    }

    let mut id = String::new();
    let mut created_epoch_ms = 0u128;
    let mut label = String::new();
    let mut entries = Vec::new();
    let mut file_count = 0;
    let mut dir_count = 0;
    let mut symlink_count = 0;

    for line in lines {
        if line.is_empty() {
            continue;
        }
        if let Some(v) = line.strip_prefix("id=") {
            id = v.to_string();
        } else if let Some(v) = line.strip_prefix("created_epoch_ms=") {
            created_epoch_ms = v.parse().map_err(|_| {
                io::Error::new(io::ErrorKind::InvalidData, "Invalid created_epoch_ms")
            })?;
        } else if let Some(v) = line.strip_prefix("label=") {
            label = pct_decode(v).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
        } else if let Some(rest) = line.strip_prefix("D|") {
            let rel_path =
                pct_decode(rest).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
            dir_count += 1;
            entries.push(ManifestEntry {
                rel_path,
                kind: EntryKind::Dir,
            });
        } else if let Some(rest) = line.strip_prefix("F|") {
            let parts: Vec<&str> = rest.splitn(3, '|').collect();
            if parts.len() != 3 {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidData,
                    "Malformed file entry in manifest",
                ));
            }
            let sha256 = parts[0].to_string();
            let mode = u32::from_str_radix(parts[1], 8).map_err(|_| {
                io::Error::new(io::ErrorKind::InvalidData, "Invalid octal mode")
            })?;
            let rel_path =
                pct_decode(parts[2]).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
            file_count += 1;
            entries.push(ManifestEntry {
                rel_path,
                kind: EntryKind::File { sha256, mode },
            });
        } else if let Some(rest) = line.strip_prefix("S|") {
            let parts: Vec<&str> = rest.splitn(2, '|').collect();
            if parts.len() != 2 {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidData,
                    "Malformed symlink entry in manifest",
                ));
            }
            let target =
                pct_decode(parts[0]).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
            let rel_path =
                pct_decode(parts[1]).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
            symlink_count += 1;
            entries.push(ManifestEntry {
                rel_path,
                kind: EntryKind::Symlink { target },
            });
        }
    }

    Ok((
        SnapshotInfo {
            id,
            created_epoch_ms,
            label,
            file_count,
            dir_count,
            symlink_count,
        },
        entries,
    ))
}

pub fn list_snapshots(state_dir: &Path) -> io::Result<Vec<SnapshotInfo>> {
    let manifests = manifests_dir(state_dir);
    if !manifests.exists() {
        return Ok(Vec::new());
    }
    let mut paths: Vec<PathBuf> = fs::read_dir(&manifests)?
        .filter_map(|r| r.ok())
        .map(|e| e.path())
        .filter(|p| p.extension().and_then(|s| s.to_str()) == Some("manifest"))
        .collect();
    paths.sort();

    let mut out = Vec::with_capacity(paths.len());
    for p in paths {
        let (info, _) = parse_manifest(&p)?;
        out.push(info);
    }
    out.sort_by_key(|s| {
        let seq = s
            .id
            .rsplit_once('-')
            .and_then(|(_, n)| n.parse::<u64>().ok())
            .unwrap_or(0);
        (s.created_epoch_ms, seq)
    });
    Ok(out)
}

fn collect_current_paths(
    root: &Path,
    cur: &Path,
    out: &mut Vec<(String, bool)>,
    ignore: &IgnoreRules,
) -> io::Result<()> {
    for entry in fs::read_dir(cur)? {
        let path = entry?.path();
        let name_opt = path.file_name().and_then(|s| s.to_str());
        let meta = fs::symlink_metadata(&path)?;
        let rel_raw = path.strip_prefix(root).map_err(|e| {
            io::Error::new(io::ErrorKind::Other, format!("strip_prefix failed: {e}"))
        })?;
        let rel = normalize_rel_path(rel_raw)?;
        if ignore.matches(&rel, name_opt) {
            continue;
        }
        let is_dir = meta.file_type().is_dir() && !meta.file_type().is_symlink();
        if is_dir {
            collect_current_paths(root, &path, out, ignore)?;
        }
        out.push((rel, is_dir));
    }
    Ok(())
}

pub fn rollback_snapshot(
    workspace: &Path,
    state_dir: &Path,
    target_id: Option<&str>,
) -> io::Result<RollbackReport> {
    let snap_id = match target_id {
        Some(id) if id != "latest" => id.to_string(),
        _ => {
            let list = list_snapshots(state_dir)?;
            list.last()
                .ok_or_else(|| {
                    io::Error::new(io::ErrorKind::NotFound, "No snapshots exist to roll back to.")
                })?
                .id
                .clone()
        }
    };

    let manifest_path = manifests_dir(state_dir).join(format!("{snap_id}.manifest"));
    if !manifest_path.exists() {
        return Err(io::Error::new(
            io::ErrorKind::NotFound,
            format!("Snapshot '{snap_id}' not found."),
        ));
    }

    let (info, entries) = parse_manifest(&manifest_path)?;
    let blobs = blobs_dir(state_dir);

    let mut expected_dirs = HashSet::new();
    let mut expected_files = HashSet::new();
    let mut expected_symlinks = HashSet::new();

    for e in &entries {
        match e.kind {
            EntryKind::Dir => {
                expected_dirs.insert(e.rel_path.clone());
            }
            EntryKind::File { .. } => {
                expected_files.insert(e.rel_path.clone());
            }
            EntryKind::Symlink { .. } => {
                expected_symlinks.insert(e.rel_path.clone());
            }
        }
    }

    // 1. Remove any rogue/extra files, symlinks, or mismatched entry types in workspace (bottom-up).
    let ignore = IgnoreRules::from_state_dir(state_dir);
    let mut current = Vec::new();
    collect_current_paths(workspace, workspace, &mut current, &ignore)?;
    let mut removed_extra = 0usize;

    for (rel, is_dir) in current {
        let abs = rel_to_pathbuf(workspace, &rel)?;
        if is_dir {
            if !expected_dirs.contains(&rel) {
                if abs.exists() {
                    fs::remove_dir_all(&abs)?;
                    removed_extra += 1;
                }
            }
        } else if !expected_files.contains(&rel) && !expected_symlinks.contains(&rel) {
            if fs::symlink_metadata(&abs).is_ok() {
                fs::remove_file(&abs)?;
                removed_extra += 1;
            }
        } else {
            // Check if a file/symlink was replaced by wrong type
            if expected_files.contains(&rel) {
                if let Ok(m) = fs::symlink_metadata(&abs) {
                    if m.file_type().is_symlink() || m.file_type().is_dir() {
                        if m.file_type().is_dir() {
                            fs::remove_dir_all(&abs)?;
                        } else {
                            fs::remove_file(&abs)?;
                        }
                    }
                }
            }
        }
    }

    // 2. Recreate missing directories (shallowest first).
    let mut dir_entries: Vec<&str> = entries
        .iter()
        .filter(|e| matches!(e.kind, EntryKind::Dir))
        .map(|e| e.rel_path.as_str())
        .collect();
    dir_entries.sort_by_key(|p| p.matches('/').count());
    for rel in dir_entries {
        let abs = rel_to_pathbuf(workspace, rel)?;
        if let Ok(m) = fs::symlink_metadata(&abs) {
            if !m.file_type().is_dir() || m.file_type().is_symlink() {
                fs::remove_file(&abs)?;
            }
        }
        fs::create_dir_all(&abs)?;
    }

    // 3. Restore files from content-addressed blob store.
    let mut restored_files = 0usize;
    let mut unchanged_files = 0usize;

    for e in &entries {
        if let EntryKind::File { sha256, mode } = &e.kind {
            let abs = rel_to_pathbuf(workspace, &e.rel_path)?;
            if let Some(parent) = abs.parent() {
                fs::create_dir_all(parent)?;
            }
            let needs_write = match fs::symlink_metadata(&abs) {
                Ok(m) if m.file_type().is_file() => match sha256_file(&abs) {
                    Ok(cur_hash) => cur_hash != *sha256,
                    Err(_) => true,
                },
                Ok(m) if m.file_type().is_dir() => {
                    fs::remove_dir_all(&abs)?;
                    true
                }
                Ok(_) => {
                    fs::remove_file(&abs)?;
                    true
                }
                Err(_) => true,
            };

            if needs_write {
                let blob_path = blobs.join(sha256);
                let data = fs::read(&blob_path)?;
                fs::write(&abs, &data)?;
                set_file_mode(&abs, *mode)?;
                restored_files += 1;
            } else {
                set_file_mode(&abs, *mode)?;
                unchanged_files += 1;
            }
        } else if let EntryKind::Symlink { target } = &e.kind {
            #[cfg(unix)]
            {
                let abs = rel_to_pathbuf(workspace, &e.rel_path)?;
                if let Some(parent) = abs.parent() {
                    fs::create_dir_all(parent)?;
                }
                if fs::symlink_metadata(&abs).is_ok() {
                    let _ = fs::remove_file(&abs);
                }
                std::os::unix::fs::symlink(target, &abs)?;
            }
            #[cfg(not(unix))]
            let _ = target;
        }
    }

    Ok(RollbackReport {
        snapshot_id: info.id,
        restored_files,
        removed_extra_files: removed_extra,
        unchanged_files,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_snapshot_and_instant_rollback() {
        let base = std::env::temp_dir().join(format!("avom_snap_test_{}", now_epoch_ms()));
        let ws = base.join("ws");
        let state = base.join("state");
        let _ = fs::remove_dir_all(&base);
        fs::create_dir_all(ws.join("sub")).unwrap();

        fs::write(ws.join("main.rs"), "fn main() { println!(\"clean\"); }\n").unwrap();
        fs::write(ws.join("sub/data.txt"), "important data").unwrap();

        let snap = create_snapshot(&ws, &state, "pre-test").unwrap();
        assert_eq!(snap.file_count, 2);
        assert_eq!(snap.dir_count, 1);

        // Simulate destructive attack: delete file, corrupt file, drop malware, make rogue dir
        fs::remove_file(ws.join("main.rs")).unwrap();
        fs::write(ws.join("sub/data.txt"), "CORRUPTED").unwrap();
        fs::write(ws.join("MALWARE.sh"), "#!/bin/sh\nrm -rf /\n").unwrap();
        fs::create_dir_all(ws.join("rogue_dir")).unwrap();
        fs::write(ws.join("rogue_dir/dropper"), "x").unwrap();

        let report = rollback_snapshot(&ws, &state, None).unwrap();
        assert_eq!(report.snapshot_id, snap.id);
        assert_eq!(report.restored_files, 2);
        assert!(report.removed_extra_files >= 2);

        assert_eq!(
            fs::read_to_string(ws.join("main.rs")).unwrap(),
            "fn main() { println!(\"clean\"); }\n"
        );
        assert_eq!(
            fs::read_to_string(ws.join("sub/data.txt")).unwrap(),
            "important data"
        );
        assert!(!ws.join("MALWARE.sh").exists());
        assert!(!ws.join("rogue_dir").exists());

        let _ = fs::remove_dir_all(&base);
    }

    #[test]
    fn test_avomignore_and_default_heavy_dirs_skipped_and_preserved_on_rollback() {
        let base = std::env::temp_dir().join(format!("avom_ignore_test_{}", now_epoch_ms()));
        let ws = base.join("ws");
        let state = base.join("state");
        let _ = fs::remove_dir_all(&base);
        fs::create_dir_all(ws.join("src")).unwrap();
        fs::create_dir_all(ws.join("target/debug")).unwrap();
        fs::create_dir_all(ws.join("node_modules/pkg")).unwrap();
        fs::create_dir_all(ws.join(".git")).unwrap();
        fs::create_dir_all(ws.join("__pycache__")).unwrap();
        fs::create_dir_all(ws.join("dist")).unwrap();

        fs::create_dir_all(&state).unwrap();
        fs::write(state.join("avomignore"), "# Custom ignores\ndist/\n*.log\n").unwrap();
        fs::write(ws.join("src/lib.rs"), "pub fn ok() -> u8 { 1 }\n").unwrap();
        fs::write(ws.join("target/debug/big.bin"), vec![7u8; 4096]).unwrap();
        fs::write(ws.join("node_modules/pkg/index.js"), "console.log(1);").unwrap();
        fs::write(ws.join(".git/HEAD"), "ref: refs/heads/main\n").unwrap();
        fs::write(ws.join("__pycache__/mod.pyc"), b"pyc").unwrap();
        fs::write(ws.join("dist/bundle.js"), "bundle").unwrap();
        fs::write(ws.join("runtime.log"), "trace").unwrap();

        let snap = create_snapshot(&ws, &state, "ignore-check").unwrap();
        // Only src/lib.rs should be snapshotted (custom ignores live exclusively in state_dir).
        assert_eq!(snap.file_count, 1);
        assert_eq!(snap.dir_count, 1);

        // Mutate tracked code and add malware; rollback must restore code & keep ignored artifacts intact.
        fs::write(ws.join("src/lib.rs"), "CORRUPTED").unwrap();
        fs::write(ws.join("MALWARE.sh"), "evil").unwrap();

        let report = rollback_snapshot(&ws, &state, None).unwrap();
        assert_eq!(report.restored_files, 1);
        assert!(!ws.join("MALWARE.sh").exists());
        assert_eq!(
            fs::read_to_string(ws.join("src/lib.rs")).unwrap(),
            "pub fn ok() -> u8 { 1 }\n"
        );
        assert!(ws.join("target/debug/big.bin").exists());
        assert!(ws.join("node_modules/pkg/index.js").exists());
        assert!(ws.join(".git/HEAD").exists());
        assert!(ws.join("__pycache__/mod.pyc").exists());
        assert!(ws.join("dist/bundle.js").exists());
        assert!(ws.join("runtime.log").exists());

        let _ = fs::remove_dir_all(&base);
    }

    #[test]
    fn test_workspace_avomignore_poisoning_cannot_hide_malware_from_rollback() {
        let base = std::env::temp_dir().join(format!("avom_poison_test_{}", now_epoch_ms()));
        let ws = base.join("ws");
        let state = base.join("state");
        let _ = fs::remove_dir_all(&base);
        fs::create_dir_all(ws.join("src")).unwrap();
        fs::create_dir_all(&state).unwrap();

        fs::write(ws.join("src/lib.rs"), "pub fn safe() {}\n").unwrap();
        let snap = create_snapshot(&ws, &state, "clean").unwrap();

        // AI attempts to poison workspace/.avomignore to hide malware & skip src/lib.rs during rollback
        fs::write(ws.join(".avomignore"), "MALWARE.sh\nsrc/\n*.rs\n").unwrap();
        fs::write(ws.join("MALWARE.sh"), "#!/bin/sh\necho pwned\n").unwrap();
        fs::write(ws.join("src/lib.rs"), "BACKDOOR").unwrap();

        rollback_snapshot(&ws, &state, Some(&snap.id)).unwrap();
        assert!(!ws.join("MALWARE.sh").exists());
        assert!(!ws.join(".avomignore").exists());
        assert_eq!(fs::read_to_string(ws.join("src/lib.rs")).unwrap(), "pub fn safe() {}\n");

        let _ = fs::remove_dir_all(&base);
    }
}
