# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

import pytest

from flatpak_installer.history import PreinstallationHistory


class TestHistoryGetterSetters:
    """ Check that we can write and re-read history data in memory
    """
    def test_app_remote(self, tmp_path) -> None:
        history = PreinstallationHistory(tmp_path / "h.yaml")
        history.record_preinstall_from_remote("flathub", "org.kde.kate")
        assert history.remote_for_app("org.kde.kate") == "flathub"

    def test_app_overrides(self, tmp_path) -> None:
        history = PreinstallationHistory(tmp_path / "h.yaml")
        history.record_app_overrides(["filesystem=~/dir1",
                                      "filesystem=~/dir2"],
                                     "org.kde.kate")
        assert history.overrides_for_app("org.kde.kate") == [
            "filesystem=~/dir1",
            "filesystem=~/dir2"
        ]

    def test_global_overrides(self, tmp_path) -> None:
        history = PreinstallationHistory(tmp_path / "h.yaml")
        history.record_global_overrides(["filesystem=~/dir1",
                                         "filesystem=~/dir2"])
        assert history.global_overrides() == [
            "filesystem=~/dir1",
            "filesystem=~/dir2"
        ]

    def test_last_attempted_image_version(self, tmp_path) -> None:
        history = PreinstallationHistory(tmp_path / "h.yaml")
        history.record_last_attempted_image_version("20261016")
        assert history.last_attempted_image_version() == "20261016"

    def test_last_completed_image_version(self, tmp_path) -> None:
        history = PreinstallationHistory(tmp_path / "h.yaml")
        history.record_last_completed_image_version("20261016")
        assert history.last_completed_image_version() == "20261016"


class TestHistoryPersistence:
    """ Check we can persist and reload the history
    """
    def test_data_identical_on_reload(self, tmp_path) -> None:
        history = PreinstallationHistory(tmp_path / "h.yaml")
        history.record_preinstall_from_remote("flathub", "org.kde.kate")
        history.record_preinstall_from_remote("ark_nightly", "org.kde.ark")
        history.record_app_overrides(["filesystem=~/dir1",
                                      "filesystem=~/dir2"],
                                      "org.kde.kate")
        history.record_global_overrides(["filesystem=~/dir1",
                                         "filesystem=~/dir2"])
        history.record_last_attempted_image_version("20261016")
        history.record_last_completed_image_version("20261016")
        history.write()

        reloaded = PreinstallationHistory(tmp_path / "h.yaml")
        assert reloaded.data == history.data


class TestVersionTrackingContext:
    """ Test that the version_tracking_context successfully
    records the last attempted version and (iff it completes) the last
    completed version
    """
    def test_successful_attempt(self, tmp_path) -> None:
        history = PreinstallationHistory(tmp_path / "h.yaml")
        with history.version_tracking_context("20261016"):
            history.record_preinstall_from_remote("flathub", "org.kde.kate")
        reloaded = PreinstallationHistory(tmp_path / "h.yaml")
        assert reloaded.last_attempted_image_version() == "20261016"
        assert reloaded.last_completed_image_version() == "20261016"

    def test_failed_attempt(self, tmp_path) -> None:
        history = PreinstallationHistory(tmp_path / "h.yaml")
        with pytest.raises(Exception):
            with history.version_tracking_context("20261016"):
                history.record_preinstall_from_remote("flathub", "org.kde.kate")
                raise ValueError
        reloaded = PreinstallationHistory(tmp_path / "h.yaml")
        assert reloaded.last_attempted_image_version() == "20261016"
        assert reloaded.last_completed_image_version() is None
