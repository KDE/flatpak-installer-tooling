<!--
SPDX-License-Identifier: CC0-1.0
SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>
-->

# Flatpak installer tooling for KDE Linux

KDE Linux includes several Flatpak applications from different remotes as part of its standard install.

This tooling processes a YAML config that specifies:

* The Flatpak remotes to configure
* The applications (and addons) to install from each
* Application-level and global overrides to sandbox settings

When run against a system with no Flatpak installations (e.g. at build time of KDE Linux), the tool applies everything specified in the config.

When run against a system with existing Flatpak installations (e.g. as a boot-time service on KDE Linux), it attempts to bring the system into line with the config, but respecting previous user interventions: an application that the user has chosen to remove, or to install from a different remote, should not be reinstalled. To enable this, a history file is written on each run, recording the state that has been reached by running this tool.

## Usage

Clone this repo and install the package using `uv pip install` into your preferred environment. (KDE Linux installs it into the system environment at build time, but virtual environments will also work.)

Then execute:

```
install-flatpaks-from-spec --spec-path /path/to/spec.yaml --history-path /path/to/history.yaml
```
