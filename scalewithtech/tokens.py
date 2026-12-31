"""Automatic token persistence: write refreshed secrets back to GitHub.

Zero-manual-involvement design (docs/SETUP.md section 2/6):

- The default GITHUB_TOKEN in Actions cannot read or write repository
  secrets, so persisting a refreshed Instagram token needs one optional
  extra secret: GH_SECRETS_PAT, a fine-grained personal access token
  scoped to THIS repository only with "Secrets: read and write" (and
  optionally "Variables: read and write" so IG_TOKEN_EXPIRES_AT can be
  kept in sync). It is free, and with no expiry date chosen it never
  needs rotating itself. Without it, refresh still happens for the
  current run and the summary warns that persistence is manual.
- Secret values are encrypted client-side with libsodium sealed boxes
  (crypto_box_seal) against the repository public key, exactly as the
  GitHub REST API requires: GET /repos/{owner}/{repo}/actions/secrets/
  public-key, then PUT .../actions/secrets/{name} with
  {encrypted_value, key_id}. PyNaCl provides the sealed box; it is a
  pinned dependency (requirements.txt) and imported lazily so a missing
  install degrades to a clear warning, never a crash.
- Nothing here ever logs or returns a secret value or the PAT. Results
  are status dicts: {"status": "updated"|"skipped"|"failed", "reason"}.
- Stdlib urllib only; the opener is injectable for tests:
  opener(method, url, headers, data, timeout) -> (status, body_bytes).
"""

from __future__ import annotations

import base64
import json
import logging
import os
import urllib.error
import urllib.request

log = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"
HTTP_TIMEOUT = 60


def _urllib_opener(method: str, url: str, headers: dict,
                   data: bytes | None, timeout: float) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def seal_secret_value(public_key_b64: str, value: str) -> str:
    """libsodium sealed-box encryption for the GitHub secrets API.

    Returns base64 ciphertext. Raises ImportError if PyNaCl is missing
    (callers turn that into a warning) and ValueError on a bad key.
    """
    from nacl.public import PublicKey, SealedBox  # lazy: optional at import

    public_key = PublicKey(base64.b64decode(public_key_b64))
    encrypted = SealedBox(public_key).encrypt(value.encode("utf-8"))
    return base64.b64encode(encrypted).decode("ascii")


def _repo(env: dict) -> str:
    """owner/repo from GITHUB_REPOSITORY (set automatically in Actions)."""
    return (env.get("GITHUB_REPOSITORY") or env.get("GH_REPO") or "").strip()


def _headers(pat: str) -> dict:
    return {"Authorization": f"Bearer {pat}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json"}


def update_github_secret(name: str, value: str, *, env: dict | None = None,
                         opener=None, sealer=None) -> dict:
    """Create/replace one repository Actions secret. Never raises.

    Gated on GH_SECRETS_PAT + GITHUB_REPOSITORY; absent either, returns
    "skipped" with the reason (the caller warns; publishing continues).
    The value and PAT never appear in the result or logs.
    """
    env = os.environ if env is None else env
    pat = (env.get("GH_SECRETS_PAT") or "").strip()
    repo = _repo(env)
    if not pat:
        return {"status": "skipped",
                "reason": "GH_SECRETS_PAT not configured; refreshed token "
                          "cannot be written back to GitHub secrets "
                          "(docs/SETUP.md section 6)"}
    if "/" not in repo:
        return {"status": "skipped",
                "reason": "GITHUB_REPOSITORY not set; cannot locate the "
                          "repository to update secrets"}
    opener = opener or _urllib_opener
    sealer = sealer or seal_secret_value
    try:
        status, body = opener(
            "GET", f"{GITHUB_API}/repos/{repo}/actions/secrets/public-key",
            _headers(pat), None, HTTP_TIMEOUT)
        payload = json.loads(body.decode("utf-8", "replace")) if body else {}
        if status >= 400 or not payload.get("key") or not payload.get("key_id"):
            return {"status": "failed",
                    "reason": f"GitHub public-key fetch failed (HTTP {status}); "
                              "check GH_SECRETS_PAT has Secrets read/write "
                              "on this repository"}
        encrypted = sealer(payload["key"], value)
        status, _body = opener(
            "PUT", f"{GITHUB_API}/repos/{repo}/actions/secrets/{name}",
            _headers(pat),
            json.dumps({"encrypted_value": encrypted,
                        "key_id": payload["key_id"]}).encode(),
            HTTP_TIMEOUT)
        if status not in (201, 204):
            return {"status": "failed",
                    "reason": f"GitHub secret update for {name} failed "
                              f"(HTTP {status}); check GH_SECRETS_PAT "
                              "permissions (Secrets: read and write, this "
                              "repository only)"}
    except ImportError:
        return {"status": "failed",
                "reason": "PyNaCl is not installed, so the secret cannot "
                          "be sealed for the GitHub API; it is pinned in "
                          "requirements.txt — check the install step"}
    except Exception as exc:  # noqa: BLE001 - persistence must not crash runs
        return {"status": "failed",
                "reason": f"GitHub secret update for {name} failed "
                          f"({type(exc).__name__})"}
    log.info("GitHub secret %s updated automatically (token rotation)", name)
    return {"status": "updated", "reason": f"{name} secret rotated automatically"}


def update_github_variable(name: str, value: str, *,
                           env: dict | None = None, opener=None) -> dict:
    """Create/replace one repository Actions variable. Never raises.

    Best-effort companion to secret rotation (keeps IG_TOKEN_EXPIRES_AT
    in sync). Needs the PAT to also have "Variables: read and write";
    without it this returns "failed"/"skipped" and nothing breaks.
    """
    env = os.environ if env is None else env
    pat = (env.get("GH_SECRETS_PAT") or "").strip()
    repo = _repo(env)
    if not pat or "/" not in repo:
        return {"status": "skipped",
                "reason": "GH_SECRETS_PAT/GITHUB_REPOSITORY not configured"}
    opener = opener or _urllib_opener
    try:
        status, _ = opener(
            "PATCH", f"{GITHUB_API}/repos/{repo}/actions/variables/{name}",
            _headers(pat),
            json.dumps({"name": name, "value": value}).encode(),
            HTTP_TIMEOUT)
        if status == 404:  # variable does not exist yet: create it
            status, _ = opener(
                "POST", f"{GITHUB_API}/repos/{repo}/actions/variables",
                _headers(pat),
                json.dumps({"name": name, "value": value}).encode(),
                HTTP_TIMEOUT)
        if status not in (201, 204):
            return {"status": "failed",
                    "reason": f"GitHub variable update for {name} failed "
                              f"(HTTP {status}); grant the PAT Variables "
                              "read/write to sync it automatically"}
    except Exception as exc:  # noqa: BLE001
        return {"status": "failed",
                "reason": f"GitHub variable update for {name} failed "
                          f"({type(exc).__name__})"}
    return {"status": "updated", "reason": f"{name} variable synced"}
