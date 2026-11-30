# SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
# SPDX-FileCopyrightText: 2026 Philip Grant <pg_kde_invent@runbox.com>

import subprocess
from collections.abc import Iterable, Sequence
from typing import Any

import gi
gi.require_version("Flatpak", "1.0")
from gi.repository import Flatpak, GLib

from .util import log


class FlatpakWrapper:
    """ Wrapper around Flatpak, using the GNOME Python API where possible,
    and the Flatpak CLI where necessary. 
    """
    def __init__(self) -> None:
        self.installation = Flatpak.Installation.new_system()
        self.contents_by_remote = {}

    def _run_cmd(self,
                 args: Sequence[str],
                 log_stdout: bool = True,
                 log_stderr: bool = True) -> tuple[str, str]:
        """ Run a Flatpak CLI command via a subprocess.
        """
        stdout, stderr = "", ""
        log(f"Executing: {' '.join(args)}")
        try:
            res = subprocess.run(args, check=True,
                                 capture_output=True, text=True)
            stdout, stderr = res.stdout, res.stderr
            return stdout, stderr
        except subprocess.CalledProcessError as exc:
            log("Exception in subprocess:", exc)
            stdout, stderr = exc.stdout, exc.stderr
            raise
        except Exception as exc:
            log("Exception:", exc)
            raise
        finally:
            if stdout and log_stdout:
                for line in stdout.splitlines():
                    log(line)
            if stderr and log_stderr:
                for line in stderr.splitlines():
                    log(line)

    def full_ref(self, remote_ref: Flatpak.Ref) -> str:
        """ Return the full 4-part ref string for the Ref object
        (e.g. "app/org.kde.kate/x86_64/stable")
        """
        p = remote_ref.props
        return f"{p.kind.name.lower()}/{p.name}/{p.arch}/{p.branch}"

    def list(self) -> Sequence[dict[str, str]]:
        """ Return a list of installed Flatpak installed apps, with each app
        represented by a dict with keys "name", "origin" and "ref". ("ref" is a
        4-part ref of the form kind/name/arch/branch.)
        """
        res = []
        for ref in self.installation.list_installed_refs():
            res.append({
                "name": ref.get_name(),
                "origin": ref.get_origin(),
                "ref": self.full_ref(ref),
            })
        return res

    ### Methods for managing and querying remotes
    def _get_remote_by_name_or_none(self, name: str) -> Flatpak.Remote | None:
        """ Return the Remote object for the remote <name> if it exists,
        else None.
        """
        try:
            return self.installation.get_remote_by_name(name)
        except GLib.GError as e:
            if e.matches(Flatpak.error_quark(),
                         Flatpak.Error.REMOTE_NOT_FOUND):
                return None
            raise

    def _remote_contents(self, remote: str) -> dict[str, Sequence[str]]:
        """ Return the contents of <remote> as a dict where each key is an
        app or runtime name, and the corresponding value is a list of full
        4-part refs. The contents of each remote are cached through the
        lifetime of the FlatpakWrapper object.
        """
        if remote not in self.contents_by_remote:
            contents = {}
            for r in self.installation.list_remote_refs_sync(remote):
                contents.setdefault(r.get_name(), []).append(self.full_ref(r))
            self.contents_by_remote[remote] = contents
        return self.contents_by_remote[remote]

    def remote_add(self, name: str, repofile_url: str) -> None:
        """ Add a remote named <name> using the repofile downloaded from
        <repofile_url>. If <name> already exists, exit without doing anything.
        We use the CLI for this: this ensures the repofile is downloaded
        using the correct UserAgent etc, which the PyGObject API doesn't
        provide for.
        """
        if self._get_remote_by_name_or_none(name):
            log(f"Remote {name} already exists: not adding it")
            return
        log(f"Adding new remote {name}")
        self._run_cmd(["flatpak", "remote-add", "--system", name, repofile_url])
        # Ensure `self.installation` sees the newly added remote
        self.installation.drop_caches()

    def remote_modify(self, name: str, attrs: dict[str, Any]) -> None:
        """ Modify the attributes of remote <name> according to the
        key-value pairs in <attrs>. Currently the only supported key is
        "collection_id".
        """
        setters = {
            "collection_id": "set_collection_id"
        }
        unsupported = attrs.keys() - setters.keys()
        if unsupported:
            raise ValueError(f"Unsupported attributes: {unsupported}")

        remote = self._get_remote_by_name_or_none(name)
        if not remote:
            raise ValueError(f"Attempted to modify nonexistent remote {name}")

        for attr, val in attrs.items():
            setter = getattr(remote, setters[attr])
            setter(val)
        remote.set_gpg_verify(True)
        log(f"Modifying remote {name}")
        self.installation.modify_remote(remote)

    def remote_info(self, remote: str, app: str) -> Sequence[str]:
        """ Return a list containing the full ref string for any ref
        available on <remote> whose app name is <app>. Equivalent to
        `flatpak remote-info --show-ref <remote> <app>` in the CLI.
        """
        return self._remote_contents(remote).get(app, [])

    ### Methods for installing and uninstalling apps
    def _new_transaction(self) -> Flatpak.Transaction:
        """ Create a Flatpak "Transaction" (a series of actions, but without
        atomic rollback) and attach logging methods to it.
        """
        def on_new_operation(_obj: Flatpak.Transaction,
                             operation: Flatpak.TransactionOperation,
                             _progress: Flatpak.TransactionProgress) -> None:
            log(f"Starting: "
                f"{operation.get_operation_type().to_string()} "
                f"{operation.get_ref()} "
                f"from {operation.get_remote()}")

        def on_operation_done(_obj: Flatpak.Transaction,
                              operation: Flatpak.TransactionOperation,
                              _commit: str | None,
                              _result: Flatpak.TransactionResult) -> None:
            log(f"Done: "
                f"{operation.get_operation_type().to_string()} "
                f"{operation.get_ref()} "
                f"from {operation.get_remote()}")

        txn = Flatpak.Transaction.new_for_installation(self.installation)
        txn.connect("new_operation", on_new_operation)
        txn.connect("operation_done", on_operation_done)
        txn.set_no_interaction(True)
        return txn

    def install(self,
                remote: str,
                apps_or_refs: Iterable[str],
                no_pull: bool = False) -> None:
        """ Install the apps in <apps_or_refs> (which can be full 4-part refs,
        or names only) from <remote>.
        """
        refs = []
        for app in apps_or_refs:
            if "/" in app:
                ref = app
            else:
                remote_refs = self.remote_info(remote, app)
                if not remote_refs:
                    raise ValueError(f"{app} does not exist in {remote}")
                if len(remote_refs) > 1:
                    raise ValueError(f"{app} has multiple refs in {remote}")
                ref = remote_refs[0]
            refs.append(ref)

        txn = self._new_transaction()
        log("Preparing install transaction...")
        txn.set_no_pull(no_pull)
        for ref in refs:
            log(f"Adding operation: install {ref} from {remote}")
            txn.add_install(remote, ref)
        log("Executing install transaction...")
        txn.run()

    def uninstall(self,
                  refs: Iterable[str],
                  disable_prune: bool = False) -> None:
        """ Uninstall the given <refs> (which must be full 4-part refs).
        """
        txn = self._new_transaction()
        log("Preparing uninstall transaction...")
        txn.set_disable_prune(disable_prune)
        for ref in refs:
            log(f"Adding operation: uninstall {ref}")
            txn.add_uninstall(ref)
        log("Executing uninstall transaction...")
        txn.run()

    def prune(self) -> None:
        log("Pruning Flatpak repo")
        self.installation.prune_local_repo()

    ### Method for applying overrides
    def override(self,
                 overrides: Iterable[str],
                 app: str | None = None) -> tuple[str, str]:
        """ Apply the given <overrides> either to the given <app>, or if
        <app> is None then globally. Uses the Flatpak CLI since the GNOME API
        doesn't expose this functionality.
        """
        args = ["--" + o.lstrip("-") for o in overrides]
        if app:
            args.append(app)
        return self._run_cmd(["flatpak", "override", "--system", *args])
