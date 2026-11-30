"""Client for the Kumpay AEO web app's MCP Deep Audit API.

Deep Audit itself runs in the Django app (local crawl + AI judge + PDF).
This wrapper only authenticates the buyer, reserves MCP credits, creates
the job, polls it, and returns the summary plus the signed PDF link.
"""
from __future__ import annotations

import time
from urllib.parse import quote

import httpx

from . import config


class KumpayApiError(RuntimeError):
    pass


class KumpayApiClient:
    def __init__(self, base_url: str | None = None,
                 service_token: str | None = None, timeout: int = 60):
        token = service_token or config.MCP_SERVICE_TOKEN
        if not token:
            raise KumpayApiError("MCP_SERVICE_TOKEN is not set")
        self._base = (base_url or config.KUMPAY_API_BASE_URL).rstrip("/")
        self._client = httpx.Client(
            timeout=timeout,
            trust_env=False,
            headers={"X-MCP-Service-Token": token,
                     "Accept": "application/json"},
        )

    def _request(self, method: str, path: str, buyer: str,
                 json: dict | None = None) -> dict:
        resp = self._client.request(
            method, self._base + path, json=json,
            headers={"X-MCP-Buyer": buyer})
        if resp.status_code >= 400:
            raise KumpayApiError(
                f"Kumpay API {resp.status_code}: {resp.text[:500]}")
        try:
            return resp.json()
        except ValueError:
            raise KumpayApiError(
                f"Kumpay API non-JSON response: {resp.text[:200]}")

    def create_deep_audit(self, target: str, buyer: str) -> dict:
        return self._request(
            "POST", "/api/mcp/deep-audit/create", buyer,
            json={"target": target})

    def get_deep_audit_status(self, analysis_id: str, buyer: str) -> dict:
        return self._request(
            "GET",
            f"/api/mcp/deep-audit/{quote(str(analysis_id), safe='')}/status",
            buyer)

    def wait_deep_audit(self, analysis_id: str, buyer: str,
                        timeout: int | None = None) -> dict:
        timeout = timeout if timeout is not None else config.CREATE_WAIT_TIMEOUT_S
        interval = max(5, config.CREATE_WAIT_INTERVAL_S)
        deadline = time.time() + timeout
        while time.time() < deadline:
            data = self.get_deep_audit_status(analysis_id, buyer)
            if data.get("status") in ("complete", "error", "interrupted"):
                return data
            time.sleep(interval)
        return self.get_deep_audit_status(analysis_id, buyer)
