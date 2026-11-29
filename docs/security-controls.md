# Security controls

| Control | How it works | Evidence |
|---|---|---|
| Sign-in lockout | django-axes locks an account after repeated failed sign-ins | `monitor/test_security.py` (lockout test) |
| Roles (deny by default) | Viewer, Operator and Admin; accounts with no role get a 403 | `monitor/test_roles.py` |
| User management | Admins create accounts and set roles; nobody can lower or deactivate their own account; superusers are not editable on screen | `monitor/test_users.py` |
| API permissions | Viewers may read; writing needs Operator or Admin | `monitor/test_users.py` (`ApiPermissionTests`) |
| Audit log | Successful saves are recorded with user, page name and record number; form contents are never stored | `monitor/test_audit.py` |
| Secrets out of source | The LoRa secret lives in `.env`; `secret.h` is generated and git-ignored | `monitor/test_firmware.py` (header generation and validation) |
| Flasher input checks | Node ID, port and sketch name are validated before reaching `arduino-cli` | `monitor/test_firmware.py` |
| Control Center settings | Only an allowlist of variables can be edited; secrets are never displayed | `monitor/test_control_settings.py` |
| Radio packet signing | HMAC-SHA256 over the packet, 8 bytes kept, compared in constant time | Hardware test (see below) |
| Replay protection | The hub accepts a packet only if its sequence number is higher than the last from that node; the node stores its counter ahead of use so reboots never reuse numbers | Hardware test (see below) |
| Backups | `backup_data` makes a consistent SQLite copy and keeps the newest 14 | `monitor/test_backup.py` |

## Hardware test record (fill in)

| Check | Expected | Date | Result |
|---|---|---|---|
| Hub and node flashed, readings reach the dashboard | `seq` rises about every 10 seconds | | |
| Node unplugged and replugged | Numbers continue upward, no `replay` message | | |
| Node flashed with a wrong secret | Hub prints `# rejected: bad mac` | | |
| Restore from a backup | Residents and audit log are present | | |

## Known limitations (confirm and update)

- `axes.W006` (lockout is not keyed on IP address) and the HTTPS deploy warnings in the desktop profile were accepted for a single-PC, loopback-only deployment. Write down the reason here.
- Bandit findings B310 in `desktop/app.py` and `monitor/publisher.py` were reviewed. Record the outcome and the date.
- The hub forgets sequence numbers when it restarts. A replay of one old packet is possible right after a hub restart.
- Backups contain residents' phone numbers. Keep the backup folder out of Git and on a protected disk.
- The LoRa secret must be rotated if it was ever committed to Git history. Record the rotation date.
