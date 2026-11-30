# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

from pytest import fixture
import yaml

from flatpak_installer.spec import RemoteSpec


@fixture
def example_remote_spec() -> dict[str, Any]:
    return yaml.safe_load("""
name: flathub
repofile_url: https://dl.flathub.org/repo/flathub.flatpakrepo
collection_id: org.flathub.Stable
apps:
    - org.kde.kwrite
    - org.mozilla.firefox:
        overrides:
        - filesystem=~/dir1
        - filesystem=~/dir2
"""
    )


class TestRemoteSpec:
    def test_app_structure_handling(self, example_remote_spec) -> None:
        """ Test that RemoteSpec yields the correct AppSpecs for apps with
        the two possible YAML structures (name only, or mapping of name to
        overrides)
        """
        remote_spec = RemoteSpec(**example_remote_spec)
        app_specs = list(remote_spec.app_specs())
        assert len(app_specs) == 2

        expected_spec_data = [
            ("org.kde.kwrite", "flathub", []),
            ("org.mozilla.firefox", "flathub",
                ["filesystem=~/dir1", "filesystem=~/dir2"]),
        ]
        for actual, expected in zip(app_specs, expected_spec_data):
            name, remote, overrides = expected
            assert actual.name == name
            assert actual.remote == remote
            assert actual.overrides == overrides
