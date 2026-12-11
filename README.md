# Orbit

**Understand your storage. Choose what to clean.**

Orbit is a native desktop storage manager for Ubuntu and Debian-based Linux systems. It combines a dark, grayscale gradient interface with separate views of the system volume and your home folder, large-file discovery, and a deliberately limited set of cleanup actions.

![Orbit interface with illustrative demo data](docs/screenshot.png)

*The screenshot uses synthetic demo data, not a real user's files or measurements.*

## Features

- **System and home views:** inspect categories, expand their breakdowns, and open locations in your file manager.
- **Large files:** filter a bounded list by size or filename and review each file in its folder.
- **Controlled cleanup:** select suggestions and review their scope and commands before confirming.
- **English and Spanish:** follows the system language automatically, with an in-app override.
- **Local history:** compare measurements and review cleanup commands, results, and errors.
- **Lightweight visual effects:** cached gradients and subtle transparency, with a Reduce transparency option. No continuous blur or background animation loop.
- **Cached startup:** saved results open immediately; a new disk scan runs only when requested. The first launch scans if no history exists.

## Requirements

Orbit currently targets **Ubuntu/Debian desktops with systemd**, Python **3.10+**, GNU coreutils, and **PyQt5 5.15**. It is not a macOS or Windows application.

The installed launcher uses `/usr/bin/python3`. Install PyQt5 for that interpreter, rather than only inside a virtual environment:

```bash
sudo apt update
sudo apt install python3 python3-pyqt5 coreutils desktop-file-utils
```

Spanish translations for standard Qt dialogs are optional:

```bash
sudo apt install qttranslations5-l10n
```

System cleanup additionally needs `systemd-run`, a desktop polkit authentication agent, `dpkg-query`, and `dpkg`. Individual actions require APT, Snap/snapd, or systemd journal tools. Snap cleanup is offered only when Snap can be queried. Flatpak storage can be measured, but Orbit does not uninstall Flatpak applications or runtimes.

## Install

```bash
git clone https://github.com/eealanoca/Orbit.git
cd Orbit
/usr/bin/python3 install.py
```

Run the installer as your regular user, **without sudo**. It installs the bundle in `~/Applications/Orbit` and adds an **Orbit** entry to your application menu. The launcher uses the icon's absolute path so it does not depend on a stale icon-theme cache.

The installer preserves local history. When updating a recognized Orbit installation, it retains the previous bundle in a timestamped backup. It refuses to replace an unrelated `Applications/Orbit` directory.

You can also run directly from the checkout:

```bash
/usr/bin/python3 launch.py
```

## Use

```bash
~/Applications/Orbit/Orbit --page system
~/Applications/Orbit/Orbit --page home
~/Applications/Orbit/Orbit --language en
~/Applications/Orbit/Orbit --language es
~/Applications/Orbit/Orbit --language auto
```

Use the language menu to select **Automatic**, **English**, or **Español**, and to reduce transparency. Language changes preserve measurements and selection.

Automatic detection checks `ORBITA_LANGUAGE`, then `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, and `LANG`, ignoring `C`/`POSIX` as interface languages. Unsupported languages fall back to English. Locale settings for command parsing do not rewrite paths or cleanup commands.

## What can be cleaned?

| Action | Scope |
| --- | --- |
| APT downloads | Runs `apt-get clean`; does not uninstall Debian packages or run `autoremove`. |
| Previous Snap revisions | Removes disabled revisions only, after revalidating that another revision is active. Old per-user revision data may also be removed by Snap. |
| Archived system journal | Runs `journalctl --vacuum-size=150M`; active journal files remain. |
| Snap download cache | Removes only root-owned regular cache files with one hard link, while the Snap manager is idle. Its service/socket states are restored and checked. |
| Personal caches | Limited to `~/.cache/pip`, `~/.cache/thumbnails`, and `~/.npm/_cacache`. Recognizable active pip/npm operations block their respective cleanup. |

Every cleanup requires selection and confirmation. Administrative actions use the system's normal authentication dialog. The helper accepts fixed action IDs, not arbitrary shell commands, paths, or package names.

Orbit does **not** automatically delete documents, downloads, projects, application bundles, mail, browser profiles, Conda environments, or the Trash. Spotify and Trash are review actions that open their own management interfaces. The uv cache is deliberately excluded.

Cache files can be regenerated, but deleted logs and old Snap revisions cannot be restored through Orbit. Removing old revisions also removes the ability to roll back to them. Close tools using a cache before cleaning it; the process checks are best-effort, not a global installer lock.

## Measurements and privacy

- Scans read sizes and metadata; they do not delete the files being analyzed.
- Work runs outside the UI thread. Scans can be stopped and have time/entry limits.
- Unknown sizes remain **Not measured**. A partial size is marked with `≥`.
- Nested rows belong to their parent and must not be added again. Hard links can share blocks.
- Displayed sizes use 1024-byte steps. Available-space figures exclude blocks reserved from the regular user.
- System and home can be separate partitions or share one. Recovered-space accounting avoids counting the same volume twice.
- Large-file discovery is a bounded sample, not an exhaustive inventory. Some default search paths use the English `Downloads`/`Documents` names; other home directories still appear in the category scan.
- Orbit has no telemetry or cloud account. Help links open externally only when requested.

History, activity logs, and preferences are stored in `~/.local/state/orbita`. The legacy directory name preserves compatibility with earlier installations. These files can contain local paths and command output; they are not part of this repository. Set `ORBITA_STATE_DIR` to use an isolated development profile.

## Test

```bash
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m unittest discover -s tests -v
```

Tests use temporary fixtures and mocked privileged commands. They cover cleanup allowlists, symbolic links, ownership and mount boundaries, hard links, busy caches, cancellation, partial scans, Snap parsing and service restoration, localization, confirmation cancellation, and per-volume accounting. They do not perform a real system cleanup.

## Remove the application

Close Orbit after any cleanup has finished. Remove only its installed bundle and launcher:

```bash
rm -rf -- "$HOME/Applications/Orbit"
rm -f -- "$HOME/.local/share/applications/local.orbit.Storage.desktop"
```

Local history and timestamped application backups are retained. Review them separately if you no longer need them. Uninstalling Orbit does not uninstall Python, Qt, or your other applications.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). In particular, never attach real scan histories, private file listings, credentials, or personal cleanup logs to a public issue.
