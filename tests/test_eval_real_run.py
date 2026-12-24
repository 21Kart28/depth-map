import pytest
import real_run


def test_run_without_a_key_stops(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        real_run.real_settings()


def test_saved_file_says_what_was_run(monkeypatch, tmp_path):
    monkeypatch.setattr(real_run, "RESULTS", tmp_path)
    path = real_run.save("themes", "test-model", "analysis v0", "the table")
    text = path.read_text(encoding="utf-8")
    assert path.name.startswith("themes-test-model-20")
    assert "- model: test-model\n- prompts: analysis v0\n" in text
    assert "- commit: " in text
    assert text.endswith("\nthe table\n")
