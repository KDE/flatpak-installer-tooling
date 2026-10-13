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

When run against a system with existing Flatpak installations (e.g. as a boot-time service on KDE Linux), it attempts to bring the system into line with the config, but respecting previous user interventions: an application that the user has chosen to remove, or to install from a different remote, should not be reinstalled.
