---
title: SourceForge mirror
description: How the SourceForge mirror picks its default downloads.
order: 70
---

# SourceForge mirror

SourceForge's existing GitHub Releases Integration mirrors published release assets. Keep that integration enabled; this workflow only updates the three default download files.

## One-time setup

1. Open [SourceForge account settings](https://sourceforge.net/auth/prefs/) and generate/copy the **Releases API Key** (see [official documentation](https://sourceforge.net/p/forge/documentation/Using%20the%20Release%20API/)). The account must have permission to change DashHub's files.
2. Open the DashHub repository's Settings → Secrets and variables → Actions. Add a repository **secret** named `SOURCEFORGE_RELEASE_API_KEY` with that value. Do not commit the key or put it in a repository variable.
3. After the workflow is on the default branch, go to Actions → **SourceForge download defaults** → Run workflow. Leave `dry_run` enabled to test without changing SourceForge. Uncheck it to apply the reconciliation. Manual runs from non-default branches are always dry runs.

## What runs automatically

When a stable desktop release is published, a run finds the latest published stable `vX.Y.Z` release (never a draft, prerelease, Companion or Server tag). Scheduled runs every two hours catch missed publish events, including those published with the default GitHub Actions token, and delayed mirror uploads.

The selected defaults are:

- Windows: `DashHub_<version>_x64-setup.exe`
- Linux: `DashHub_<version>_amd64.AppImage`
- macOS: `DashHub_<version>_aarch64.dmg` (the Intel DMG remains in the version folder)

An already-correct set of defaults is a no-op. Before any changes, the script verifies all three mirrored installers against the GitHub release assets' size and SHA-256. It retries temporarily unavailable mirror files and checks again on the next scheduled run. It refuses to overwrite a newer default with an older release. Only outdated platform defaults are changed; the public `best_release.json` endpoint is polled to confirm the final mapping. If SourceForge cannot confirm all three settings, the workflow reports failure and a subsequent run reconciles the remaining ones. The workflow never uploads or deletes files and never changes DashHub's updater.

Public status: https://sourceforge.net/projects/dashhub/best_release.json
