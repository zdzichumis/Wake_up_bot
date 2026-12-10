
#!/usr/bin/env python3

import copy
import os
import subprocess
import sys
from pathlib import Path

import nbformat
from nbconvert import HTMLExporter


def run_git(*args, input_data=None):
    """Execute a Git command and return its stdout."""
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        input=input_data,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    if result.returncode != 0:
        error = result.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(error.strip())

    return result.stdout


# Locate repository root.
root_result = subprocess.run(
    ["git", "rev-parse", "--show-toplevel"],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)

if root_result.returncode != 0:
    print("Error: Not running inside a Git repository.", file=sys.stderr)
    sys.exit(1)

REPO_ROOT = Path(
    root_result.stdout.decode("utf-8").rstrip("\r\n")
)


def get_staged_notebooks():
    """Return staged notebook paths under notebooks/."""
    output = run_git(
        "diff",
        "--cached",
        "--name-only",
        "-z",
        "--diff-filter=ACMR",
        "--",
        "notebooks/",
    )

    paths = [
        os.fsdecode(path)
        for path in output.split(b"\0")
        if path
    ]

    return sorted(
        path for path in paths
        if path.lower().endswith(".ipynb")
    )


def get_index_entry(relative_path):
    """Return staged file's (mode, object_id), or None."""
    output = run_git(
        "ls-files",
        "--stage",
        "-z",
        "--",
        relative_path,
    )

    if not output:
        return None

    record = output.split(b"\0", 1)[0]
    metadata = record.split(b"\t", 1)[0]

    mode, object_id, stage = metadata.split()

    if stage != b"0":
        raise RuntimeError(
            f"Unmerged Git index entry: {relative_path}"
        )

    return mode.decode("ascii"), object_id.decode("ascii")


def read_index_file(relative_path):
    """Read a file from Git index."""
    entry = get_index_entry(relative_path)

    if entry is None:
        return None

    _, object_id = entry

    return run_git("cat-file", "blob", object_id)


def write_index_file(relative_path, content, mode="100644"):
    """Write content directly to Git index."""
    object_id = run_git(
        "hash-object",
        "-w",
        "--stdin",
        input_data=content,
    ).decode("ascii").strip()

    run_git(
        "update-index",
        "--add",
        "--cacheinfo",
        f"{mode},{object_id},{relative_path}",
    )


def read_worktree_file(relative_path):
    """Read a file from working tree, or return None."""
    path = REPO_ROOT.joinpath(*relative_path.split("/"))

    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def write_worktree_file(relative_path, content):
    """Write a file to working tree."""
    path = REPO_ROOT.joinpath(*relative_path.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def get_html_path(notebook_path):
    """
    Map:
        notebooks/subfolder/example.ipynb

    To:
        artifacts/notebook_outputs/subfolder/example.html
    """
    relative_path = notebook_path[len("notebooks/"):]

    return (
        Path("artifacts")
        / "notebook_outputs"
        / Path(relative_path)
    ).with_suffix(".html").as_posix()


def clear_notebook_outputs(notebook):
    """Remove outputs and execution counts from all code cells."""
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None

    return notebook


def process_notebook(notebook_path, exporter):
    """Export staged notebook and clear outputs in both versions."""

    # Read the notebook from Git index.
    index_entry = get_index_entry(notebook_path)

    if index_entry is None:
        raise RuntimeError(
            f"Notebook missing from Git index: {notebook_path}"
        )

    file_mode, object_id = index_entry

    original_content = run_git(
        "cat-file",
        "blob",
        object_id,
    )

    # Read the current working-tree version.
    worktree_content = read_worktree_file(notebook_path)

    # Parse staged notebook.
    notebook = nbformat.reads(
        original_content.decode("utf-8"),
        as_version=4,
    )

    # Export HTML BEFORE clearing outputs.
    html, _ = exporter.from_notebook_node(
        copy.deepcopy(notebook)
    )

    html_content = html.encode("utf-8")

    # Clear outputs in the staged notebook.
    clear_notebook_outputs(notebook)

    cleaned_content = nbformat.writes(notebook).encode("utf-8")

    # Update Git index with the cleaned notebook.
    write_index_file(
        notebook_path,
        cleaned_content,
        mode=file_mode,
    )

    # Clean the working-tree version independently.
    if worktree_content is not None:

        if worktree_content == original_content:
            # Both versions were identical, so reuse the same result.
            cleaned_worktree_content = cleaned_content

        else:
            # Preserve unstaged code modifications while clearing outputs.
            worktree_notebook = nbformat.reads(
                worktree_content.decode("utf-8"),
                as_version=4,
            )

            clear_notebook_outputs(worktree_notebook)

            cleaned_worktree_content = (
                nbformat.writes(worktree_notebook).encode("utf-8")
            )

        write_worktree_file(
            notebook_path,
            cleaned_worktree_content,
        )

    # Generate corresponding HTML artifact.
    html_path = get_html_path(notebook_path)

    old_html_index = read_index_file(html_path)
    old_html_worktree = read_worktree_file(html_path)

    # Stage generated HTML.
    write_index_file(
        html_path,
        html_content,
        mode="100644",
    )

    # Avoid overwriting independently modified HTML files.
    can_update_worktree = (
        (
            old_html_index is None
            and old_html_worktree is None
        )
        or (
            old_html_index is not None
            and old_html_worktree == old_html_index
        )
    )

    if can_update_worktree:
        write_worktree_file(
            html_path,
            html_content,
        )
    else:
        print(
            f"  Preserved independently modified file: {html_path}"
        )

    print(f"  Exported: {notebook_path} -> {html_path}")



def main():
    notebooks = get_staged_notebooks()

    if not notebooks:
        print("No staged notebooks found. Nothing to do.")
        return 0

    exporter = HTMLExporter()

    print(f"Processing {len(notebooks)} staged notebook(s)...")

    for notebook_path in notebooks:
        process_notebook(notebook_path, exporter)

    print("Notebook processing completed.")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())

    except Exception as error:
        print(
            f"\nNotebook hook failed: {error}",
            file=sys.stderr,
        )
        sys.exit(1)
