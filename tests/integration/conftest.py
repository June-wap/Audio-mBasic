"""Pytest configuration for Agent D integration tests (registers custom markers)."""


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "integration_audio: Full Story -> Quality -> Approval Gate -> Audio V1.1 integration tests",
    )
