"""Validation tests for all three Helm charts and Kubernetes security rules."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CHARTS = ("followupfinder-ai", "followupfinder-backend", "followupfinder-frontend")
COMMON_EXPECTED_KINDS = {
    "ConfigMap",
    "Role",
    "RoleBinding",
    "Secret",
    "ServiceAccount",
    "Deployment",
    "PodDisruptionBudget",
    "HorizontalPodAutoscaler",
    "Service",
    "ServiceMonitor",
}


@pytest.mark.skipif(shutil.which("helm") is None, reason="helm CLI not installed")
@pytest.mark.parametrize("chart", CHARTS)
def test_helm_chart_lint_and_eleven_resources(chart: str) -> None:
    chart_dir = REPO_ROOT / "deployment" / "helm" / chart

    lint = subprocess.run(["helm", "lint", str(chart_dir)], capture_output=True, text=True)
    assert lint.returncode == 0, lint.stdout + lint.stderr

    rendered = subprocess.run(
        [
            "helm",
            "template",
            chart,
            str(chart_dir),
            "-n",
            "followupfinder",
            "--api-versions",
            "monitoring.coreos.com/v1/ServiceMonitor",
        ],
        capture_output=True,
        text=True,
    )
    assert rendered.returncode == 0, rendered.stderr

    kinds = {
        line.split(":", 1)[1].strip()
        for line in rendered.stdout.splitlines()
        if line.startswith("kind:")
    }
    assert COMMON_EXPECTED_KINDS.issubset(kinds)
    if chart == "followupfinder-ai":
        assert "Ingress" not in kinds
    else:
        assert "Ingress" in kinds
    if chart == "followupfinder-frontend":
        assert "host: followupfinder.online" in rendered.stdout
        assert "host: www.followupfinder.online" in rendered.stdout
        assert "host: followupfinder.anandkumarjarvis.in" in rendered.stdout
    if chart == "followupfinder-backend":
        assert "host: api.followupfinder.online" in rendered.stdout
        assert "host: followupfinder-api.anandkumarjarvis.in" in rendered.stdout
    assert "NetworkPolicy" in kinds
    assert "automountServiceAccountToken: false" in rendered.stdout
    assert "allowPrivilegeEscalation: false" in rendered.stdout
    assert "type: RollingUpdate" in rendered.stdout
    assert "maxSurge: 1" in rendered.stdout
    assert "maxUnavailable: 0" in rendered.stdout
    assert "type: Recreate" not in rendered.stdout
    assert "maxUnavailable:" in rendered.stdout
    assert "app.kubernetes.io/version:" in rendered.stdout
    assert "mongodb+srv://" not in rendered.stdout
