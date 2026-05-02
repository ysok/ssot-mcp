"""Prefect job_variables must mirror Git-related settings so workers clone the same host as the API."""

from ssot_mcp.config import Settings
from ssot_mcp.services.prefect_trigger import _prefect_flow_env_job_variables


def test_prefect_flow_env_includes_gitlab_and_ssl():
    s = Settings(
        gitlab_base_url="https://gitlab.example.com",
        gitlab_ssl_verify=False,
        gitlab_token="gl-secret",
    )
    jv = _prefect_flow_env_job_variables(s)
    assert jv["env.GITLAB_BASE_URL"] == "https://gitlab.example.com"
    assert jv["env.GITLAB_SSL_VERIFY"] == "false"
    assert jv["env.GITLAB_TOKEN"] == "gl-secret"


def test_prefect_flow_env_ssl_verify_true_string():
    s = Settings(gitlab_ssl_verify=True)
    jv = _prefect_flow_env_job_variables(s)
    assert jv["env.GITLAB_SSL_VERIFY"] == "true"
