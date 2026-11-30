# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

import platform
from collections.abc import Iterable
from enum import Enum, auto
from typing import Any

from .flatpak_wrapper import FlatpakWrapper
from .history import PreinstallationHistory
from .installed_state import InstalledState
from .spec import AppSpec, PreinstalledFlatpakSpec, RemoteSpec
from .util import log


class Action(Enum):
    INSTALL = auto()
    CHANGE_REMOTE = auto()
    APPLY_OVERRIDES = auto()
    UPDATE_HISTORY = auto()


class Preinstaller:
    """ The main orchestrator class, which determines the actions needed from
    the spec and the preinstall history, and executes them via the command
    wrapper.
    """
    def __init__(self,
                 spec: PreinstalledFlatpakSpec,
                 history: PreinstallationHistory) -> None:
        self.flatpak = FlatpakWrapper()
        self.spec = spec
        self.history = history
        self.starting_installed_state = InstalledState.from_current_state()

    @classmethod
    def image_version(cls) -> str:
        return platform.freedesktop_os_release()["IMAGE_VERSION"]

    def should_run_for_this_image(self) -> tuple[bool, str]:
        """ By comparing this image version identifier with the images on which
        we made our last attempt and last successful attempt to run the
        Flatpak install process, determine whether we need to run the process
        on this version.
        """
        current = self.image_version()
        last_attempted = self.history.last_attempted_image_version()
        last_completed = self.history.last_completed_image_version()
        if last_completed and last_completed >= current:
            return False, f"Already completed a run on image {last_completed}"
        if last_attempted and last_attempted > current:
            # Avoid running if we made even a failed attempt on a later image
            # (i.e. if we're currently booted into an older image)
            return False, f"Already attempted a run on image {last_attempted}"
        return True, ""

    ##### Methods related to applying overrides
    def override_for_app(self, app: str, overrides: Iterable[str]) -> None:
        """ Reset the system-level overrides for <app> and apply the given
        <overrides>. Granular resetting of individual overrides is not
        currently supported by the Flatpak CLI
        (https://github.com/flatpak/flatpak/issues/5854).
        """
        self.flatpak.override(["--reset"], app)
        if overrides:
            self.flatpak.override(overrides, app)
        self.history.record_app_overrides(overrides, app)
        self.history.write()

    def override_globally(self, overrides: Iterable[str]) -> None:
        """ Reset the system-level global overrides and apply the given
        <overrides>
        """
        self.flatpak.override(["--reset"], None)
        if overrides:
            self.flatpak.override(overrides, None)
        self.history.record_global_overrides(overrides)
        self.history.write()

    def apply_global_override_changes(self) -> None:
        """ Determine whether the global overrides in the spec have changed,
        and apply the new ones if necessary.
        """
        overrides = self.spec.global_overrides
        previous = self.history.global_overrides()
        if set(previous) != set(overrides):
            self.override_globally(overrides)

    ##### Methods related to (re)installing apps
    def configure_remote(self, remote_spec: RemoteSpec) -> None:
        """ Configure the remote in the system-level Flatpak config.
        Our `remote_add` only takes efffect once and ignores existing repos.
        So the repofile is only read in order to set up the initial config,
        and then future config changes should be handled by the remote repo
        updating its remote config file).
        """
        self.flatpak.remote_add(remote_spec.name, remote_spec.repofile_url)
        if remote_spec.collection_id:
            self.flatpak.remote_modify(remote_spec.name,
                {"collection_id": remote_spec.collection_id})

    def install_apps(self, remote: str, apps: Iterable[str]) -> None:
        """ Install several apps from a single remote using a single
        `flatpak install` command. We can't get more efficient by trying to
        use a single command across multiple remotes, because Flatpak can't yet
        non-interactively resolve priority rules where the same app exists
        on different remotes: https://github.com/flatpak/flatpak/issues/5421
        """
        try:
            self.flatpak.install(remote, apps)
        finally:
            # Even if something failed, try to figure out what got installed
            # and record in the history that we installed it
            current_installed_state = InstalledState.from_current_state()
            for app in apps:
                if current_installed_state.app_is_installed_from(app, remote):
                    self.history.record_preinstall_from_remote(remote, app)
            self.history.write()

    def change_remote_for_app(self,
                              app: str,
                              new_remote: str,
                              current_remote: str,
                              current_ref: str) -> None:
        """ Install <app> (currently installed from <current_remote>) from
        <new_remote> instead, choosing an appropriate strategy based on the
        refs used for the app on each remote.
        """
        new_refs = self.flatpak.remote_info(new_remote, app)
        if not new_refs:
            raise ValueError(f"No available ref for {app} on {new_remote}")
        if len(new_refs) > 1:
            raise ValueError(f"Multiple refs for {app} on {new_remote}")

        if new_refs[0] == current_ref:
            self._change_remote_same_ref(current_ref, new_remote,
                                         current_remote)
        else:
            self._change_remote_different_ref(new_refs[0], new_remote,
                                              current_ref)
        self.history.record_preinstall_from_remote(new_remote, app)
        self.history.write()

    def _change_remote_same_ref(self,
                                ref: str,
                                new_remote: str,
                                current_remote: str) -> None:
        # If the ref used for the app on both remotes is the same (in effect,
        # if the same branch name is used on both remotes), the app can't be
        # installed from both remotes simultaneously. To be as safe as
        # possible we:
        # 1. Check the remote is accessible over the network (already done by
        # fetching the ref details via `self.flatpak.remote_info()`)
        # 2. Uninstall the app from the old remote, using `disable_prune=True`
        # so that any fallback reinstall can be done purely using data on disk
        # 3. Install the app from the new remote. If this succeeds, then prune
        # the local repo to remove the data left behind on disk
        # 4. In the case that (3) failed, we attempt to reinstall from the
        # old remote (using the on-disk data retained by `disable_prune`)
        # before re-throwing
        self.flatpak.uninstall([ref], disable_prune=True)
        try:
            self.flatpak.install(new_remote, [ref])
        except Exception:
            log(f"Failed to install {ref} from {new_remote}: reinstalling "
                f"from {current_remote} before exiting")
            self.flatpak.install(current_remote, [ref], no_pull=True)
            log(f"Error when installing from {new_remote} was:")
            raise
        self.flatpak.prune()

    def _change_remote_different_ref(self,
                                     new_ref: str,
                                     new_remote: str,
                                     current_ref: str) -> None:
        # If the branch is different between the two remotes, the app can be
        # installed from both remotes simultaneously. So we:
        # 1. Install the app from the new remote
        # 2. Uninstall the app from the old remote
        # This should be the safer order, since the uninstall is less likely
        # to fail than the install.
        self.flatpak.install(new_remote, [new_ref])
        self.flatpak.uninstall([current_ref])

    def actions_for_app(self,
                        app_spec: AppSpec
                        ) -> Iterable[tuple[Action, dict[str, Any]]] | None:
        """ For a given app, remote and list of overrides, examine the current
        installed state and the preinstall history to determine whether a
        re/install and/or an override command is needed. As far as possible,
        we avoid reversing any user actions.
        """
        current_state = self.starting_installed_state.app_instances(app_spec.name)
        if len(current_state) > 1:
            log(f"Multiple installations of {app_spec.name}: skipping.")
            return
        elif current_state:
            current_ref, current_remote = current_state[0]
        else:
            current_ref, current_remote = None, None

        preinstalled_remote = self.history.remote_for_app(app_spec.name)
        preinstalled_overrides = self.history.overrides_for_app(app_spec.name)

        if current_remote:
            # --- Already installed app

            # Reinstall it only in the case where both (1) the remote given
            # in the spec is different from where the app was *originally*
            # preinstalled from, AND (2) the remote it's *currently*
            # installed from is the same as where it was originally
            # preinstalled from - i.e. if the user has intentionally switched
            # to a different source, we don't alter that.
            if (app_spec.remote != preinstalled_remote and
                preinstalled_remote == current_remote):
                yield (Action.CHANGE_REMOTE,
                       {"current_remote": current_remote,
                        "current_ref": current_ref})

            # If the app is already installed from the remote in the spec,
            # but the history doesn't reflect that, then update the history.
            # This could be because the history failed to be written, or
            # because user had already installed the app before we added it
            # to the preinstall spec - in which case we "adopt" the app and
            # manage it as if it had been preinstalled.
            if (app_spec.remote != preinstalled_remote and
                app_spec.remote == current_remote):
                yield (Action.UPDATE_HISTORY, {})

            # Reset and reapply the override only if the overrides in the spec
            # are different from the original preinstall. This will reverse
            # user-applied system-level overrides (via `run0 flatpak override`)
            # but preserve user-level overrides (via `flatpak override-user` or
            # typical user GUI tools).
            if set(preinstalled_overrides) != set(app_spec.overrides):
                yield (Action.APPLY_OVERRIDES, {})
        else:
            # --- Not currently installed app
            # Install it only if we hadn't previously preinstalled it - i.e.
            # if the user had intentionally uninstalled it, we don't alter that
            if not preinstalled_remote:
                yield (Action.INSTALL, {})
                # Apply overrides if there are any
                if app_spec.overrides:
                    yield (Action.APPLY_OVERRIDES, {})

    def apply_actions_for_apps(self, remote_spec: RemoteSpec) -> None:
        """ For all the apps specified for a remote, determine which need to be
        re/installed, and which need overrides applied, then execute the
        actions.
        """
        action_queues = {a: [] for a in Action}
        for app_spec in remote_spec.app_specs():
            for action, details in self.actions_for_app(app_spec) or ():
                action_queues[action].append((app_spec, details))

        to_install = [app_spec.name for app_spec, _
                      in action_queues[Action.INSTALL]]
        if to_install:
            self.install_apps(remote_spec.name, to_install)

        if action_queues[Action.UPDATE_HISTORY]:
            for app_spec, _ in action_queues[Action.UPDATE_HISTORY]:
                log(f"{app_spec.name} already installed from "
                    f"{remote_spec.name}: adding to history")
                self.history.record_preinstall_from_remote(remote_spec.name,
                                                           app_spec.name)
            self.history.write()

        for app_spec, details in action_queues[Action.CHANGE_REMOTE]:
            self.change_remote_for_app(app_spec.name,
                                       app_spec.remote,
                                       details["current_remote"],
                                       details["current_ref"])

        for app_spec, _ in action_queues[Action.APPLY_OVERRIDES]:
            self.override_for_app(app_spec.name, app_spec.overrides)

    ##### Entrypoint to orchestrate the process
    def run(self) -> None:
        should_run, why_not = self.should_run_for_this_image()
        if not should_run:
            log(f"Not running: {why_not}")
            return
        with self.history.version_tracking_context(self.image_version()):
            for rs in self.spec.remote_specs:
                self.configure_remote(rs)
                self.apply_actions_for_apps(rs)
            self.apply_global_override_changes()
