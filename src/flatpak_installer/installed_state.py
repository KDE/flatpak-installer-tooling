# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

from collections.abc import Iterable, Sequence
from typing import Self

from .flatpak_wrapper import FlatpakWrapper


class InstalledState:
    """ Representation of the state of a Flatpak install: per app, track which
    ref(s) are installed from which remote(s)
    """
    def __init__(self, data: dict[str, dict[str, str]]) -> None:
        """ Initialize from data in the format
        {app: {ref1: remote1, ref2: remote2, ...}}
        """
        self.data = data

    @classmethod
    def from_flatpak_installed_refs(cls,
                                    ref_info: Iterable[dict[str, str]]
                                    ) -> Self:
        """ Create an instance from an iterable of dicts, where each dict
        has the keys "name", "origin" and "ref".
        """
        data = {}
        for d in ref_info:
            data.setdefault(d["name"], {})[d["ref"]] = d["origin"]
        return cls(data)

    @classmethod
    def from_current_state(cls) -> Self:
        """ Create an instance from the current installed state, as obtained
        from the PyGObject API
        """
        ref_info = FlatpakWrapper().list()
        return cls.from_flatpak_installed_refs(ref_info)

    def app_instances(self, app: str) -> Sequence[tuple[str, str]]:
        """ Return installed instances of <app> in the structure
        [(ref1: remote1), ...] .
        """
        return list(self.data.get(app, {}).items())

    def app_is_installed_from(self, app: str, remote: str) -> bool:
        """ Return True if <app> is installed from <remote>.
        """
        return remote in self.data.get(app, {}).values()
