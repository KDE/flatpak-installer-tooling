# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

from collections.abc import Sequence

from pytest import fixture

from flatpak_installer.installed_state import InstalledState


@fixture
def flatpak_installed_refs() -> Sequence[dict[str, str]]:
    return [
        {
            "name": "org.kde.kcalc",
            "origin": "kcalc-nightly",
            "ref": "app/org.kde.kcalc/x86_64/master",
        },
        {
            "name": "org.kde.keepsecret",
            "origin": "keepsecret-nightly",
            "ref": "app/org.kde.keepsecret/x86_64/master",
        },
        {
            "name": "org.kde.keepsecret",
            "origin": "flathub",
            "ref": "app/org.kde.keepsecret/x86_64/stable",
        },
        {
            "name": "org.kde.kolourpaint",
            "origin": "flathub",
            "ref": "app/org.kde.kolourpaint/x86_64/stable",
        },
    ]



class TestInstalledState:
    def test_from_flatpak_output(self, flatpak_installed_refs) -> None:
        """ Test that the output of `FlatpakWrapper.list()` is
        processed and recorded correctly.
        """
        state = InstalledState.from_flatpak_installed_refs(flatpak_installed_refs)

        assert state.app_is_installed_from("org.kde.kcalc", "kcalc-nightly")
        assert state.app_is_installed_from("org.kde.kolourpaint", "flathub")

        assert set(state.app_instances("org.kde.keepsecret")) == {
            ("app/org.kde.keepsecret/x86_64/master", "keepsecret-nightly"),
            ("app/org.kde.keepsecret/x86_64/stable", "flathub"),
        }
