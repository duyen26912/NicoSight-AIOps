from src.config import Settings


def test_agent_max_iterations_default_matches_env_example():
    assert Settings(_env_file=None).agent_max_iterations == 6


def test_env_example_value_is_accepted(monkeypatch):
    monkeypatch.setenv("AGENT_MAX_ITERATIONS", "6")
    assert Settings(_env_file=None).agent_max_iterations == 6


def test_chat_session_limits_defaults_match_env_example():
    s = Settings(_env_file=None)
    assert s.chat_max_sessions == 500 and s.chat_session_ttl_minutes == 120
