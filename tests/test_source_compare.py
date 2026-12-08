from rag_workbench.source_compare.core import _safe_error_summary


def test_error_summary_redacts_credentials():
    error = RuntimeError(
        "request to https://alice:secret-pass@example.test failed with "
        "Bearer bearer-secret and API key sk-test-secret"
    )

    summary = _safe_error_summary(error, "sk-test-secret")

    assert "alice" not in summary
    assert "secret-pass" not in summary
    assert "bearer-secret" not in summary
    assert "sk-test-secret" not in summary
    assert summary.strip()
