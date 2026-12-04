from crash_analyzer import analyze_crash_text, analyze_latest_crash, MAX_BYTES


def test_new_diagnostics():
    for message, category in [("Connection refused", "network"), ("No space left on device", "disk"), ("AccessDeniedException", "permissions")]:
        assert analyze_crash_text(message)[0]["category"] == category


def test_graphics_category_not_duplicated():
    findings = analyze_crash_text("GLFW error; shader compilation")
    assert [f["category"] for f in findings] == ["graphics"]


def test_latest_report_reads_tail(tmp_path):
    folder = tmp_path / "crash-reports"
    folder.mkdir()
    report = folder / "crash.txt"
    report.write_bytes(b"x" * (MAX_BYTES + 100) + b"\nConnection refused")
    name, findings = analyze_latest_crash(tmp_path)
    assert name == "crash.txt"
    assert findings[0]["category"] == "network"
