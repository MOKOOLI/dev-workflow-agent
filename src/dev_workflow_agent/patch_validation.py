"""Strict, in-memory validation for review-only unified diff proposals."""

from __future__ import annotations

import re
from typing import Any

_MAX_PATCH_BYTES = 64 * 1024
_MAX_SOURCE_BYTES = 64 * 1024
_MAX_FILES = 5
_PATH_PATTERN = re.compile(r"^[^\x00]+$")
_HUNK_PATTERN = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?$")


class PatchValidationError(ValueError):
    """A proposed patch is malformed, unsafe, or does not match source context."""


def _validate_path(path: str) -> str:
    if (
        not isinstance(path, str)
        or not path
        or len(path) > 500
        or path.startswith("/")
        or "\\" in path
        or not _PATH_PATTERN.fullmatch(path)
        or any(part in {"", ".", ".."} for part in path.split("/"))
    ):
        raise PatchValidationError("Patch contains an unsafe repository-relative path.")
    return path


def _parse_header_path(line: str, prefix: str) -> str:
    if not line.startswith(prefix):
        raise PatchValidationError("Unified diff is missing a valid file header.")
    raw_path = line[len(prefix) :].split(chr(9), 1)[0]
    if not raw_path.startswith(("a/", "b/")):
        raise PatchValidationError("Patch file headers must use a/ and b/ repository paths.")
    return _validate_path(raw_path[2:])


def _apply_file_diff(
    lines: list[str],
    index: int,
    source_text: str,
) -> tuple[str, int, bool]:
    source_lines = source_text.splitlines()
    output_lines: list[str] = []
    source_cursor = 0
    changed = False
    hunk_count = 0

    while index < len(lines) and lines[index].startswith("@@ "):
        match = _HUNK_PATTERN.fullmatch(lines[index])
        if not match:
            raise PatchValidationError("Patch contains an invalid unified-diff hunk header.")
        old_start = int(match.group(1))
        old_count = int(match.group(2) or "1")
        new_start = int(match.group(3))
        new_count = int(match.group(4) or "1")
        if old_count == 0 and new_count == 0:
            raise PatchValidationError("Empty diff hunks are not allowed.")

        target = old_start if old_count == 0 else old_start - 1
        if target < source_cursor or target > len(source_lines):
            raise PatchValidationError("Patch hunks overlap or point outside the source file.")
        expected_new_start = len(output_lines) if new_count == 0 else len(output_lines) + 1
        if new_start != expected_new_start:
            raise PatchValidationError("Patch hunk new-line position is inconsistent.")

        output_lines.extend(source_lines[source_cursor:target])
        old_segment: list[str] = []
        new_segment: list[str] = []
        old_seen = 0
        new_seen = 0
        index += 1

        while old_seen < old_count or new_seen < new_count:
            if index >= len(lines):
                raise PatchValidationError("Patch hunk ended before its declared line counts.")
            line = lines[index]
            index += 1
            if line.startswith(chr(92) + " No newline at end of file"):
                continue
            if not line:
                raise PatchValidationError("Patch hunk contains a line without a diff marker.")
            marker, content = line[0], line[1:]
            if marker == " ":
                old_segment.append(content)
                new_segment.append(content)
                old_seen += 1
                new_seen += 1
            elif marker == "-":
                old_segment.append(content)
                old_seen += 1
                changed = True
            elif marker == "+":
                new_segment.append(content)
                new_seen += 1
                changed = True
            else:
                raise PatchValidationError("Patch hunk contains an unsupported line marker.")
            if old_seen > old_count or new_seen > new_count:
                raise PatchValidationError("Patch hunk exceeds its declared line counts.")

        while index < len(lines) and lines[index].startswith(chr(92) + " No newline at end of file"):
            index += 1

        expected = source_lines[target : target + old_count]
        if expected != old_segment:
            raise PatchValidationError("Patch context does not match the exact source file.")
        output_lines.extend(new_segment)
        source_cursor = target + old_count
        hunk_count += 1

    if hunk_count == 0 or not changed:
        raise PatchValidationError("Each file must contain at least one real change.")
    output_lines.extend(source_lines[source_cursor:])
    new_text = "\n".join(output_lines)
    if source_text.endswith("\n"):
        new_text += "\n"
    return new_text, index, changed


def validate_unified_diff(
    patch_text: str,
    source_files: dict[str, str],
    allowed_paths: list[str],
) -> dict[str, Any]:
    """Validate a proposed diff entirely in memory; never writes or executes it.

    Only existing files explicitly present in both the supplied source mapping
    and evidence-linked allowlist can be modified. New files, deleted files,
    binary patches, mode changes, renames, and other paths are rejected.
    """
    try:
        if not isinstance(patch_text, str) or not patch_text.strip():
            raise PatchValidationError("Patch is empty.")
        if len(patch_text.encode("utf-8")) > _MAX_PATCH_BYTES:
            raise PatchValidationError("Patch exceeds the 64 KiB validation limit.")
        allowed = {_validate_path(path) for path in allowed_paths}
        if not allowed:
            raise PatchValidationError("No evidence-linked files are approved for patching.")
        if len(allowed) > _MAX_FILES:
            raise PatchValidationError("At most five evidence-linked files may be patched.")

        lines = patch_text.splitlines()
        index = 0
        seen_paths: set[str] = set()
        validated_files: list[dict[str, str]] = []

        while index < len(lines):
            if lines[index].startswith("diff --git "):
                index += 1
                continue
            if lines[index].startswith("index "):
                index += 1
                continue
            if lines[index].startswith((
                "new file mode ",
                "deleted file mode ",
                "old mode ",
                "new mode ",
                "rename from ",
                "rename to ",
                "GIT binary patch",
                "Binary files ",
            )):
                raise PatchValidationError("File creation, deletion, rename, mode and binary changes are not allowed.")
            if not lines[index].startswith("--- "):
                raise PatchValidationError("Expected a unified diff file header.")
            old_path = _parse_header_path(lines[index], "--- ")
            index += 1
            if index >= len(lines):
                raise PatchValidationError("Unified diff is missing its new-file header.")
            new_path = _parse_header_path(lines[index], "+++ ")
            index += 1
            if old_path != new_path:
                raise PatchValidationError("Renames and cross-path patches are not allowed.")
            path = old_path
            if path not in allowed:
                raise PatchValidationError("Patch targets a file not linked by diagnostic evidence.")
            if path not in source_files:
                raise PatchValidationError("Exact source content is unavailable for a patch target.")
            if path in seen_paths:
                raise PatchValidationError("A file may appear only once in a patch.")
            source_text = source_files[path]
            if not isinstance(source_text, str) or len(source_text.encode("utf-8")) > _MAX_SOURCE_BYTES:
                raise PatchValidationError("Source file is not eligible for bounded validation.")

            new_text, index, _ = _apply_file_diff(lines, index, source_text)
            seen_paths.add(path)
            validated_files.append({"path": path, "new_content": new_text})

            if len(validated_files) > _MAX_FILES:
                raise PatchValidationError("Patch exceeds the five-file validation limit.")

        if not validated_files:
            raise PatchValidationError("No modified files were found in the patch.")
        return {
            "valid": True,
            "files": validated_files,
            "errors": [],
            "applied": False,
            "written_to_disk": False,
            "requires_human_approval": True,
        }
    except (PatchValidationError, UnicodeEncodeError) as exc:
        return {
            "valid": False,
            "files": [],
            "errors": [str(exc)],
            "applied": False,
            "written_to_disk": False,
            "requires_human_approval": True,
        }
