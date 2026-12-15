# Runbook

## Add a user
Sign in as Admin, open Users, choose Add user, pick a role. Use Edit to change a role or deactivate an account. You cannot change your own role.

## Add a sensor node
1. Nodes page, Add node, enter the exact node ID (letters, digits, `-` or `_`, up to 20).
2. Flash it: `python manage.py flash_node --sketch hydrohomie_node --node-id <ID> --port COMx`.
3. Set an alert threshold for it on the Thresholds page.

## A node shows Offline
1. Check power and that the node's LED or serial monitor shows `# tx ...` lines.
2. Check the hub's screen or serial output for `# rejected: bad mac` (secret mismatch) or `# rejected: replay`.
3. Check the antenna and distance. Look at the RSSI shown on the hub screen.

## `# rejected: replay` after erasing a node's storage
The node's counter restarted at zero. Power-cycle the hub so it forgets the old counter.

## Rotate the LoRa secret
1. Put a new 32 or more character secret in `.env` as `LORA_SHARED_SECRET`.
2. Flash the hub, then every node.
3. Confirm readings arrive again. Packets signed with the old secret are rejected.

## Someone is locked out
`python manage.py axes_reset_username <username>` clears the lockout for one user. `python manage.py axes_reset` clears all lockouts.

## Reset an authenticator
If an Admin loses their authenticator and backup codes, run `python manage.py reset_authenticator <username>` on the hub PC. The user's OTP devices are removed and their next sign-in requires setting up a new authenticator. The reset is recorded in the audit log.

## Back up and restore
Backup: `python manage.py backup_data` (copies go to the `backups` folder in the data folder). Restore: stop the services, copy a backup over the live database file, start the services, then check that residents and the audit log are present.

## GSM SMS backup
The hub sketch configures the SMS service center with `GSM_SMSC` (default Globe/TM: `+639170000130`; Smart/TNT/Sun commonly use `+639180000101`). Set it to `""` to leave the SIM's own SMSC number untouched. SIM800L is 2G only and needs a supply of about 4 V that can deliver 2 A peaks. Connect the module GND to hub GND, module TX to GPIO4, and module RX to GPIO6.

## Public site is not updating
Open Public site. It shows whether publishing is configured, the last success and the last error. Use Send now to retry. Check `PUBLIC_SITE_URL` and `PUBLIC_SITE_TOKEN` in Settings.
