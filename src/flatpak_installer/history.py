# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

import contextlib
import os
from collections.abc import Generator, Iterable
from pathlib import Path
from typing import Any

import yaml

from .util import log


class PreinstallationHistory:
    """ Manages the on-disk record of what has historically been preinstalled.
    We use this to detect changes in the preinstall spec, to respect any
    uninstalls done by the user, and to avoid rerunning the process against
    system image version that aren't new.
    """
    def __init__(self, file_path_str: str) -> None:
        self.file_path = Path(file_path_str)
        self.data = self._read_data()

    def _read_data(self) -> dict[str, Any]:
        if self.file_path.exists():
            with open(self.file_path) as f:
                return yaml.safe_load(f)
        else:
            log(f"No existing history file at {self.file_path}")
            return {}

    def write(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.file_path.with_suffix(".tmp")
        with open(temp_path, "w") as f:
            yaml.dump(self.data, f)
        os.rename(temp_path, self.file_path)

    @contextlib.contextmanager
    def version_tracking_context(self,
                                 version: str) -> Generator[None, None, None]:
        """ Context manager to record in the history that a run was attempted
        against a specific image version, and (if applicable) that it
        completed successfully.
        """
        self.record_last_attempted_image_version(version)
        self.write()
        yield
        self.record_last_completed_image_version(version)
        self.write()

    ### Data getters
    def remote_for_app(self, app: str) -> str:
        return self.data.get("apps", {}).get(app, {}).get("remote", "")

    def overrides_for_app(self, app: str) -> Iterable[str]:
        return self.data.get("apps", {}).get(app, {}).get("overrides", [])

    def global_overrides(self) -> Iterable[str]:
        return self.data.get("global_overrides", [])

    def last_attempted_image_version(self) -> str | None:
        return self.data.get("last_attempted_image_version")

    def last_completed_image_version(self) -> str | None:
        return self.data.get("last_completed_image_version")

    ### Data setters. These operate in memory: the caller is responsible
    ### for deciding when to persist, by calling .write()
    def record_preinstall_from_remote(self,
                                      remote: str,
                                      app: str) -> None:
        self.data.setdefault("apps", {}).setdefault(app, {})["remote"] = remote

    def record_app_overrides(self,
                             overrides: Iterable[str],
                             app: str) -> None:
        if not overrides:
            # For brevity in the saved file, record the absence of overrides
            # through the absence of the key, rather than setting value to []
            self.data.get("apps", {}).get(app, {}).pop("overrides", None)
        else:
            (self.data.setdefault("apps", {})
                .setdefault(app, {})
                ["overrides"]) = list(overrides)

    def record_global_overrides(self, overrides: Iterable[str]) -> None:
        if not overrides:
            self.data.pop("global_overrides", None)
        else:
            self.data["global_overrides"] = list(overrides)

    def record_last_attempted_image_version(self, version: str) -> None:
        self.data["last_attempted_image_version"] = version

    def record_last_completed_image_version(self, version: str) -> None:
        self.data["last_completed_image_version"] = version
