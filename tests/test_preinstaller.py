# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

from collections.abc import Sequence

from pytest import fixture

from flatpak_installer.history import PreinstallationHistory
from flatpak_installer.installed_state import InstalledState
from flatpak_installer.preinstaller import Preinstaller, Action
from flatpak_installer.spec import PreinstalledFlatpakSpec, AppSpec


## Fixtures simulating a state that exercises the scenarios we want to test
@fixture
def history(tmp_path) -> PreinstallationHistory:
    """ Mock history for testing purposes
    """
    h = PreinstallationHistory(tmp_path / "h.yaml")
    h.record_preinstall_from_remote("flathub", "org.kde.krita")
    h.record_preinstall_from_remote("flathub", "org.kde.krename")
    h.record_preinstall_from_remote("ark-nightly", "org.kde.ark")
    h.record_preinstall_from_remote("gwenview-nightly", "org.kde.gwenview")
    h.record_preinstall_from_remote("kcalc-nightly", "org.kde.kcalc")
    h.record_preinstall_from_remote("flathub", "org.kde.digikam")
    h.record_app_overrides(["filesystem=~/photos"], "org.kde.digikam")
    return h


@fixture
def installed_state() -> InstalledState:
    return InstalledState.from_flatpak_installed_refs([
        {
            "name": "org.kde.krita",
            "origin": "flathub",
            "ref": "org.kde.krita/x86_64/stable"
        },
        {
            "name": "org.kde.elisa",
            "origin": "flathub",
            "ref": "org.kde.elisa/x86_64/stable"},
        {
            "name": "org.kde.ark",
            "origin": "ark-nightly",
            "ref": "org.kde.ark/x86_64/master"
        },
        {
            "name": "org.kde.gwenview",
            "origin": "flathub",
            "ref": "org.kde.gwenview/x86_64/stable"
        },
        {
            "name": "org.kde.kcalc",
            "origin": "random-remote",
            "ref": "org.kde.kcalc/x86_64/stable"
        },
        {
            "name": "org.kde.digikam",
            "origin": "flathub",
            "ref": "org.kde.digikam/x86_64/stable"
        },
    ])


@fixture
def spec() -> PreinstalledFlatpakSpec:
    return PreinstalledFlatpakSpec.from_yaml(
"""
remotes:
    - name: flathub
      repofile_url: https://dl.flathub.org/repo/flathub.flatpakrepo
      apps:
        - org.kde.kwrite
        - org.mozilla.firefox:
            overrides:
                - filesystem=~/dir1
        - org.kde.krita
        - org.kde.elisa
        - org.kde.krename
        - org.kde.ark
        - org.kde.gwenview
        - org.kde.kcalc
        - org.kde.digikam:
            overrides:
                - filesystem=~/videos
"""
    )


@fixture
def preinstaller(spec, history, installed_state) -> Preinstaller:
    pi = Preinstaller(spec, history)
    pi.starting_installed_state = installed_state
    return pi


class TestPreinstallerAppActions:
    """ Test that the preinstaller chooses the correct app actions for
    various scenarios.
    """
    def _find_app_spec(self,
                       pi: Preinstaller,
                       remote: str,
                       app: str) -> AppSpec | None:
        for rspec in pi.spec.remote_specs:
            if rspec.name == remote:
                for aspec in rspec.app_specs():
                    if aspec.name == app:
                        return aspec

    def _sort_actions(self, actions: Iterable[tuple[Action, dict[str, Any]]]
                      ) -> Sequence[Action, dict[str, Any]]:
        """ Sort the output of actions_for_app() alphabetically by the action
        type, for convenience in assertions.
        """
        return sorted(actions, key=lambda a: a[0].name)

    def test_new_app(self, preinstaller) -> None:
        """ App in the spec, not in the history or the installed state -
        we install it.
        """
        aspec = self._find_app_spec(preinstaller, "flathub", "org.kde.kwrite")
        actions = self._sort_actions(preinstaller.actions_for_app(aspec))
        assert actions == [
            (Action.INSTALL, {}),
        ]

    def test_new_app_with_overrides(self, preinstaller) -> None:
        """ App in the spec, not in history or installed state, with
        overrides - we install it and apply the overrides:
        """
        aspec = self._find_app_spec(preinstaller, "flathub", "org.mozilla.firefox")
        actions = self._sort_actions(preinstaller.actions_for_app(aspec))
        assert actions == [
            (Action.APPLY_OVERRIDES, {}),
            (Action.INSTALL, {}),
        ]

    def test_existing_installed_app_in_history(self, preinstaller) -> None:
        """ App in the spec, already installed and in the history - no action.
        """
        aspec = self._find_app_spec(preinstaller, "flathub", "org.kde.krita")
        actions = self._sort_actions(preinstaller.actions_for_app(aspec))
        assert actions == []

    def test_existing_installed_app_not_in_history(self, preinstaller) -> None:
        """ App in the spec, already installed but not in the history - we
        update the history accordingly.
        """
        aspec = self._find_app_spec(preinstaller, "flathub", "org.kde.elisa")
        actions = self._sort_actions(preinstaller.actions_for_app(aspec))
        assert actions == [
            (Action.UPDATE_HISTORY, {})
        ]

    def test_app_removed_by_user(self, preinstaller) -> None:
        """ App in the spec, not installed, but shown in the history, so
        we assume the user chose to uninstall.
        """
        aspec = self._find_app_spec(preinstaller, "flathub", "org.kde.krename")
        actions = self._sort_actions(preinstaller.actions_for_app(aspec))
        assert actions == []

    def test_app_change_remote(self, preinstaller) -> None:
        """ App in the spec, but the current state and the history have it
        installed from a different remote - we move it.
        """
        aspec = self._find_app_spec(preinstaller, "flathub", "org.kde.ark")
        actions = self._sort_actions(preinstaller.actions_for_app(aspec))
        assert actions == [
            (Action.CHANGE_REMOTE, {"current_remote": "ark-nightly",
                                    "current_ref": "org.kde.ark/x86_64/master"})
        ]

    def test_app_remote_changed_but_not_in_history(self, preinstaller) -> None:
        """ App in the spec and the current state from the same remote,
        but the history shows it installed from a different one -
        we update the history.
        """
        aspec = self._find_app_spec(preinstaller, "flathub", "org.kde.gwenview")
        actions = self._sort_actions(preinstaller.actions_for_app(aspec))
        assert actions == [
            (Action.UPDATE_HISTORY, {})
        ]

    def test_app_remote_changed_by_user(self, preinstaller) -> None:
        """ App in the spec, but current state shows it installed from a
        remote that doesn't match the spec or the history. We assume the user
        chose this and don't change the remote.
        """
        aspec = self._find_app_spec(preinstaller, "flathub", "org.kde.kcalc")
        actions = self._sort_actions(preinstaller.actions_for_app(aspec))
        assert actions == []

    def test_app_overrides_changed(self, preinstaller) -> None:
        """ App already installed, but the overrides in the spec do not match
        those in the history - we apply the overrides from the spec
        """
        aspec = self._find_app_spec(preinstaller, "flathub", "org.kde.digikam")
        actions = self._sort_actions(preinstaller.actions_for_app(aspec))
        assert actions == [
            (Action.APPLY_OVERRIDES, {})
        ]
