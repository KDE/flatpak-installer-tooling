# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

from argparse import ArgumentParser

from .history import PreinstallationHistory
from .preinstaller import Preinstaller
from .spec import PreinstalledFlatpakSpec


def run(spec_path: str, history_path: str) -> None:
    spec = PreinstalledFlatpakSpec.from_yaml_file_at(spec_path)
    history = PreinstallationHistory(history_path)
    preinstaller = Preinstaller(spec, history)
    preinstaller.run()


def main() -> None:
    p = ArgumentParser()
    p.add_argument("--spec-path", help="Path to YAML spec file")
    p.add_argument("--history-path", help="Path to preinstall history file")
    args = p.parse_args()
    run(args.spec_path, args.history_path)
