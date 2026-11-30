# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Self

import yaml


@dataclass(kw_only=True)
class AppSpec:
    name: str
    remote: str
    overrides: Iterable[str] | None = None

    def __post_init__(self) -> None:
        # In case <overrides> was None, i.e. the 'overrides' key was
        # present in the YAML key with no values.
        self.overrides = self.overrides or []


@dataclass(kw_only=True)
class RemoteSpec:
    name: str
    repofile_url: str
    collection_id: str | None = None
    apps: Iterable[str | dict[str, dict[str, Any]]] | None = None

    def app_specs(self) -> Iterable[AppSpec]:
        # An app can be represented in the original YAML either by a string,
        # or by a mapping of a strings to a mapping (where the only currently
        # valid key in the submapping is "overrides"). Translate both those
        # cases to AppSpec objects.
        if self.apps:
            for app in self.apps:
                if isinstance(app, str):
                    app_name, kwargs = app, {}
                else:
                    # <app> should be a 1-key dict that looks like:
                    # {"org.mozilla.firefox":
                    #    {"overrides": ["filesystem=xdg-config/gtk-3.0:ro"]}
                    # }
                    if not (isinstance(app, dict) and len(app) == 1):
                        raise ValueError(f"Invalid app data structure {app}")
                    app_name, kwargs = next(iter(app.items()))
                yield AppSpec(name=app_name, remote=self.name, **kwargs)


class PreinstalledFlatpakSpec:
    """ Class representing the structure of
    /usr/share/kde-linux/preinstalled-flatpak-spec.yaml
    """
    def __init__(self, *,
                 remotes: Iterable[dict[str, Any]] | None = None,
                 global_overrides: Iterable[str] | None = None) -> None:
        self.remote_specs = [RemoteSpec(**r) for r in remotes or ()]
        self.global_overrides = global_overrides or []

    @classmethod
    def from_yaml(cls, yaml_data: str) -> Self:
        data = yaml.safe_load(yaml_data)
        return cls(**data)

    @classmethod
    def from_yaml_file_at(cls, yaml_file_path: str) -> Self:
        with open(yaml_file_path) as f:
            yaml_data = f.read()
        return cls.from_yaml(yaml_data)
