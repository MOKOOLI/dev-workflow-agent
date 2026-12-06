from dev_workflow_agent.patch_validation import validate_unified_diff


def test_accepts_valid_diff_only_for_allowlisted_exact_source():
    patch = """--- a/src/app.py
+++ b/src/app.py
@@ -1,2 +1,2 @@
-value = 1
+value = 2
 print(value)
"""
    result = validate_unified_diff(
        patch,
        {"src/app.py": "value = 1\nprint(value)\n"},
        ["src/app.py"],
    )
    assert result["valid"] is True
    assert result["files"][0]["new_content"] == "value = 2\nprint(value)\n"
    assert result["applied"] is False
    assert result["written_to_disk"] is False
    assert result["requires_human_approval"] is True


def test_rejects_path_traversal_and_absolute_paths():
    traversal = """--- a/../secret.txt
+++ b/../secret.txt
@@ -1 +1 @@
-old
+new
"""
    absolute = """--- a//etc/passwd
+++ b//etc/passwd
@@ -1 +1 @@
-old
+new
"""
    assert not validate_unified_diff(traversal, {}, ["../secret.txt"])["valid"]
    assert not validate_unified_diff(absolute, {}, ["/etc/passwd"])["valid"]


def test_rejects_files_not_named_by_diagnostic_evidence():
    patch = """--- a/src/unrelated.py
+++ b/src/unrelated.py
@@ -1 +1 @@
-old
+new
"""
    result = validate_unified_diff(
        patch, {"src/unrelated.py": "old\n"}, ["src/related.py"]
    )
    assert result["valid"] is False
    assert "not linked by diagnostic evidence" in result["errors"][0]


def test_rejects_stale_or_mismatched_source_context():
    patch = """--- a/src/app.py
+++ b/src/app.py
@@ -1 +1 @@
-old_value = 1
+new_value = 2
"""
    result = validate_unified_diff(
        patch, {"src/app.py": "current_value = 1\n"}, ["src/app.py"]
    )
    assert result["valid"] is False
    assert "does not match" in result["errors"][0]


def test_rejects_invalid_hunk_counts_and_binary_patch():
    bad_hunk = """--- a/src/app.py
+++ b/src/app.py
@@ -1,2 +1,2 @@
-old
+new
"""
    binary = "GIT binary patch\nliteral 4\n"
    assert not validate_unified_diff(
        bad_hunk, {"src/app.py": "old\n"}, ["src/app.py"]
    )["valid"]
    assert not validate_unified_diff(
        binary, {"src/app.py": "old\n"}, ["src/app.py"]
    )["valid"]


def test_rejects_new_file_deletion_and_empty_change():
    new_file = """--- /dev/null
+++ b/src/new.py
@@ -0,0 +1 @@
+value = 1
"""
    delete_file = """--- a/src/app.py
+++ /dev/null
@@ -1 +0,0 @@
-value = 1
"""
    empty = """--- a/src/app.py
+++ b/src/app.py
@@ -1 +1 @@
 value = 1
"""
    assert not validate_unified_diff(new_file, {}, ["src/new.py"])["valid"]
    assert not validate_unified_diff(
        delete_file, {"src/app.py": "value = 1\n"}, ["src/app.py"]
    )["valid"]
    assert not validate_unified_diff(
        empty, {"src/app.py": "value = 1\n"}, ["src/app.py"]
    )["valid"]
