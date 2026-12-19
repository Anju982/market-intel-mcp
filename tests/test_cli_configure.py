import stat

from app.cli.configure import _mask, _serialize, _write_env


def test_mask_short_value_fully_redacted():
    assert _mask("abc") == "***"


def test_mask_long_value_shows_only_edges():
    masked = _mask("sk-abcdefghijklmnop")
    assert masked.startswith("sk-")
    assert masked.endswith("op")
    assert "abcdefghijklmn" not in masked


def test_mask_none_reports_not_set():
    assert _mask(None) == "(not set)"


def test_serialize_plain_value():
    assert _serialize("FOO", "bar") == "FOO=bar"


def test_serialize_empty_value_quoted():
    assert _serialize("FOO", "") == 'FOO=""'


def test_serialize_value_with_space_quoted_and_escaped():
    assert _serialize("FOO", 'has "quotes" and spaces') == 'FOO="has \\"quotes\\" and spaces"'


def test_write_env_substitutes_template_values(tmp_path):
    template = tmp_path / ".env.example"
    template.write_text("# comment\nFOO=placeholder\nBAR=placeholder\n")
    env_path = tmp_path / ".env"

    _write_env(env_path, template, existing={}, collected={"FOO": "real_value"})

    content = env_path.read_text()
    assert "FOO=real_value" in content
    assert "BAR=placeholder" in content  # untouched key carried over verbatim
    assert "# comment" in content


def test_write_env_sets_restrictive_permissions(tmp_path):
    env_path = tmp_path / ".env"

    _write_env(env_path, None, existing={}, collected={"FOO": "secret"})

    mode = stat.S_IMODE(env_path.stat().st_mode)
    assert mode == 0o600


def test_write_env_backs_up_existing_file(tmp_path):
    env_path = tmp_path / ".env"
    env_path.write_text("FOO=old_value\n")

    _write_env(env_path, None, existing={"FOO": "old_value"}, collected={"FOO": "new_value"})

    backups = list(tmp_path.glob(".env.bak.*"))
    assert len(backups) == 1
    assert "FOO=old_value" in backups[0].read_text()
    assert stat.S_IMODE(backups[0].stat().st_mode) == 0o600
    assert "FOO=new_value" in env_path.read_text()


def test_write_env_carries_over_unmanaged_existing_keys(tmp_path):
    env_path = tmp_path / ".env"

    _write_env(
        env_path,
        None,
        existing={"CUSTOM_KEY": "keep_me"},
        collected={"FOO": "new_value"},
    )

    content = env_path.read_text()
    assert "CUSTOM_KEY=keep_me" in content
    assert "FOO=new_value" in content
