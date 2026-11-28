---
name: mobile-and-electron-security-auditor
description: Audits AndroidManifest.xml, iOS Info.plist, and Electron BrowserWindow configs for nodeIntegration: true, contextIsolation: false, webSecurity: false, cleartext HTTP traffic, debuggable release builds, and unguarded exported components. Use when auditing mobile or desktop apps.
---

# Mobile (Android / iOS) & Electron Security Auditor

- **Domain:** AppSec & SAST
- **Standards & Framework:** OWASP MASVS & Electron Security Checklist
- **Target File Patterns:** `AndroidManifest.xml`, `Info.plist`, `*.js`, `*.ts`, `*.mjs`, `*.cjs`, `*.xml`, `*.plist`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir> --verify-determinism` to detect deterministic findings.
2. Inspect each flagged line in context to verify true positives vs. intentional test fixtures.
3. Apply minimal surgical fixes and re-run `scripts/audit.py` to confirm resolution.

## Automated CLI Scanner (`scripts/audit.py`)
```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Remediation |
| :--- | :--- | :--- | :--- |
| `ELEC-NODE-INT` | **CRITICAL** | Electron Renderer Enabled nodeIntegration: true | Set nodeIntegration: false and expose narrow IPC APIs via contextBridge in preload scripts. |
| `ELEC-NO-ISOLATION` | **CRITICAL** | Electron contextIsolation Disabled or webSecurity Disabled | Keep contextIsolation: true, webSecurity: true, and sandbox: true on every BrowserWindow. |
| `MOB-CLEARTEXT` | **HIGH** | Cleartext HTTP Allowed (Android usesCleartextTraffic / iOS NSAllowsArbitraryLoads) | Disable cleartext traffic globally and enforce HTTPS with Network Security Config / ATS. |
| `MOB-DEBUGGABLE` | **HIGH** | Android Application Explicitly Marked Debuggable | Remove android:debuggable='true' from AndroidManifest.xml so release builds are never debuggable. |
