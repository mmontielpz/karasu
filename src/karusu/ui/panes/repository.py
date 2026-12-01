"""Workspace: what Git reports, the files, and engineering document references. Read-only."""

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.markup import escape
from textual.widget import Widget
from textual.widgets import Collapsible, Static, Tree

from karusu.app import RepositoryError, RepositorySnapshot, read_text_file
from karusu.ui.dialogs import TextDialog
from karusu.ui.panes.base import Pane
from karusu.ui.text import clean, one_line


def identity_text(snapshot: RepositorySnapshot, problem: str) -> str:
    branch = snapshot.branch or "detached HEAD"
    head = snapshot.head[:12] if snapshot.head else "no commits yet"
    count = len(snapshot.changes)
    state = (
        "clean"
        if not count
        else f"{count}{'+' if snapshot.changes_truncated else ''} changed or untracked"
    )
    lines = [
        f"{clean(snapshot.name)} · {clean(branch)} · {head}",
        f"Working tree: {state}",
        f"Root: {clean(snapshot.root)}",
        f"Remote: {clean(snapshot.remote) if snapshot.remote else 'none'}",
    ]
    if problem:
        lines.append(f"! Could not refresh; showing earlier results: {clean(problem)}")
    return "\n".join(lines)


def changes_text(snapshot: RepositorySnapshot) -> str:
    if not snapshot.changes:
        return "No changes."
    lines = [f"{change.code} {one_line(change.path)}" for change in snapshot.changes]
    if snapshot.changes_truncated:
        lines.append("… list shortened")
    return "\n".join(lines)


def worktrees_text(snapshot: RepositorySnapshot) -> str:
    lines = []
    for tree in snapshot.worktrees:
        where = tree.branch or (tree.head[:12] if tree.head else "no commits")
        notes = f" [{', '.join(tree.notes)}]" if tree.notes else ""
        current = " (this one)" if tree.path == snapshot.root else ""
        lines.append(f"{one_line(tree.path)}\n    {clean(where)}{notes}{current}")
    return "\n".join(lines) or "None reported."


def _label(name: str) -> str:
    """Tree labels are parsed as markup, so a file name must be escaped."""
    return escape(one_line(name))


class WorkspacePane(Pane):
    NAME = "workspace"
    TITLE = "Workspace"
    KEY = "F7"
    BINDINGS: ClassVar = [
        Binding("u", "refresh", "Refresh"),
        Binding("m", "reference", "Reference document"),
    ]

    def compose(self) -> ComposeResult:
        yield Static("", id="identity", markup=False)
        with VerticalScroll(id="facts", can_focus=False):
            with Collapsible(title="Changes", id="changes-box"):
                yield Static("", id="changes", markup=False)
            with Collapsible(title="Worktrees", id="worktrees-box"):
                yield Static("", id="worktrees", markup=False)
            with Collapsible(title="Engineering document references", id="documents-box"):
                yield Static("", id="documents", markup=False)
        yield Tree("files", id="files")

    def on_mount(self) -> None:
        self._files: tuple[str, ...] | None = None
        self.refresh_view()

    def primary(self) -> Widget:
        return self.query_one("#files", Tree)

    def refresh_view(self) -> None:
        snapshot = self.controller.repository
        self.query_one("#identity", Static).update(
            identity_text(snapshot, self.controller.repository_problem)
        )
        self.query_one("#changes", Static).update(changes_text(snapshot))
        self.query_one("#changes-box", Collapsible).title = f"Changes · {len(snapshot.changes)}"
        self.query_one("#worktrees", Static).update(worktrees_text(snapshot))
        self.query_one(
            "#worktrees-box", Collapsible
        ).title = f"Worktrees · {len(snapshot.worktrees)}"
        documents = self.controller.documents()
        self.query_one("#documents", Static).update(
            "\n".join(
                f"{'✓ current' if current else '! changed or missing'}  {one_line(d.path)}\n"
                f"    {d.id} · sha256 {d.sha256[:12]}"
                for d, current in documents
            )
            or "None. Highlight a Markdown file and press m."
        )
        self.query_one(
            "#documents-box", Collapsible
        ).title = f"Engineering document references · {len(documents)}"
        if snapshot.files != self._files:  # Rebuilding would collapse what was opened.
            self._files = snapshot.files
            self._build_tree(snapshot)

    def _build_tree(self, snapshot: RepositorySnapshot) -> None:
        tree = self.query_one("#files", Tree)
        tree.clear()
        tree.root.set_label(
            _label(
                f"{snapshot.name} · {len(snapshot.files)} file(s)"
                f"{' shown, more omitted' if snapshot.files_truncated else ''}"
            )
        )
        folders = {(): tree.root}
        split = [tuple(path.rstrip("/").split("/")) for path in snapshot.files]
        # Directories first, then files, each alphabetically.
        for parts, path in sorted(
            zip(split, snapshot.files, strict=True),
            key=lambda pair: [(i == len(pair[0]) - 1, part) for i, part in enumerate(pair[0])],
        ):
            for depth in range(1, len(parts)):
                prefix = parts[:depth]
                if prefix not in folders:
                    folders[prefix] = folders[prefix[:-1]].add(_label(prefix[-1]))
            folders[parts[:-1]].add_leaf(_label(parts[-1]), data=path)
        tree.root.expand()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool:
        if action == "reference":
            path = self._highlighted()
            return path is not None and path.endswith(".md")
        return True

    def _highlighted(self) -> str | None:
        found = self.query("#files")
        node = found.first().cursor_node if found else None
        return node.data if node else None

    def on_tree_node_highlighted(self) -> None:
        self.refresh_bindings()

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        event.stop()
        path = event.node.data
        if path is None:
            return
        try:
            text, cut = read_text_file(self.controller.repository.root, path)
        except RepositoryError as error:
            self.app.notify(str(error), severity="warning", markup=False)
            return
        note = "\n… preview shortened" if cut else ""
        self.app.push_screen(
            TextDialog(f"{one_line(path)} (read-only)", clean(text) + note or "(empty file)")
        )

    def action_reference(self) -> None:
        path = self._highlighted()
        if path and self.attempt(lambda: self.controller.add_document(path)):
            self.app.notify(f"Referenced {one_line(path)}", markup=False)

    def action_refresh(self) -> None:
        self.app.run_worker(
            self.controller.refresh_repository(), group="repository", exclusive=True
        )
