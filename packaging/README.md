# Moved

This folder only keeps the addresses that people already use. The files now live in `deploy/` (Docker, systemd, udev, Microsoft Store) and `tools/` (bundle, local installs, checks).

| Old address                          | New address                             |
| ------------------------------------ | --------------------------------------- |
| `packaging/docker/compose.yaml`      | `deploy/docker/compose.yaml`            |
| `packaging/docker/compose.bridge.yaml` | `deploy/docker/compose.bridge.yaml`   |
| `packaging/install-linux.sh`         | `tools/local-install/install-linux.sh`  |

`tools/checks/test_moved_files.py` checks that the copies stay identical.

Every other move, and what to do about it: [Move to the new folders](../docs/server/migrate-folders.md).
