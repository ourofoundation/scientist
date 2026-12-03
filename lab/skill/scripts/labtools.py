"""Shared pieces of the lab scripts: the Ouro client, where a campaign's runs
go, and waiting on a run.

These scripts need ouro-py, pymatgen and crystaldb, so run them with the
materials pyenv (`~/.pyenv/versions/materials/bin/python`), not the system
Python that notebook.py is happy with.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
NOTEBOOK = Path(os.environ.get("SCIENTIST_NOTEBOOK") or REPO / "lab" / "notebook")
TERMINAL = ("success", "error", "timed-out", "cancelled")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def client():
    """An ouro-py client. OURO_API_KEY comes from the shell or the repo's .env."""
    env = REPO / ".env"
    if "OURO_API_KEY" not in os.environ and env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.strip().split("=", 1)
                os.environ.setdefault(key, value.strip("\"'"))
    if "OURO_API_KEY" not in os.environ:
        sys.exit("OURO_API_KEY is not set (shell or the repo's .env).")
    logging.getLogger("ouro").setLevel(logging.WARNING)
    from ouro import Ouro

    return Ouro(api_key=os.environ["OURO_API_KEY"])


def where(campaign: str) -> tuple[str, str]:
    """(org id, team id) from the 'Where runs go' line of a campaign.md."""
    path = NOTEBOOK / "campaigns" / campaign / "campaign.md"
    if not path.exists():
        sys.exit(f"No campaign at {path}")
    text = path.read_text()
    start = text.find("Where runs go")
    ids = UUID.findall(text[start : start + 600]) if start >= 0 else []
    if len(ids) < 2:
        sys.exit(f"{path}: 'Where runs go' needs an org id and a team id.")
    return ids[0], ids[1]


def wait(ouro, action_id: str, timeout: float = 1800, poll: float = 3):
    """Poll one run until it ends. Returns the action, or None on timeout:
    a timeout here says nothing about the run, so look it up again later."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(poll)
        try:
            action = ouro.routes.retrieve_action(action_id)
        except Exception:
            continue  # a dropped request is not a failed run
        if action.status in TERMINAL:
            return action
    return None


def wait_many(
    ouro,
    action_ids,
    *,
    mode: str = "all",
    timeout: float = 1800,
    poll: float = 5,
):
    """Poll multiple runs together until ``all`` or ``any`` finish (or timeout).

    Delegates to ``ouro.routes.wait_actions`` when available; otherwise polls
    only pending ids each round. Returns the latest Action for each id in input
    order (check ``action.status in TERMINAL`` if timeout elapsed).
    """
    ordered = [str(aid) for aid in action_ids]
    if not ordered:
        return []
    wait_fn = getattr(ouro.routes, "wait_actions", None)
    if callable(wait_fn):
        try:
            return wait_fn(
                ordered,
                mode=mode,
                poll_interval=poll,
                timeout=timeout,
                raise_on_error=False,
            )
        except TimeoutError as exc:
            actions = getattr(exc, "actions", None)
            if actions is not None:
                return actions

    unique = list(dict.fromkeys(ordered))
    actions = {}
    pending = list(unique)
    deadline = time.time() + timeout
    while True:
        still = []
        for aid in pending:
            try:
                action = ouro.routes.retrieve_action(aid)
                actions[aid] = action
            except Exception:
                still.append(aid)
                continue
            if action.status not in TERMINAL:
                still.append(aid)
        pending = still
        done = (not pending) if mode == "all" else (len(pending) < len(unique))
        if done or time.time() >= deadline:
            return [actions.get(aid) for aid in ordered]
        time.sleep(min(poll, max(0.0, deadline - time.time())))


def payload(action) -> dict:
    """A finished run's response as a dict (its error body when it failed)."""
    data = action.final_data if action.status == "success" else action.response
    return data if isinstance(data, dict) else {"raw": str(data)[:500]}


def create_file(ouro, **kwargs):
    """A file asset with the team's audience: public in a public team, else
    organization. Campaign files are not made private (Matt, 2026-11-17).
    ouro-py wants `visibility` spelled out, so try public first."""
    try:
        return ouro.files.create(visibility="public", **kwargs)
    except Exception as error:  # an internal team refuses public assets
        if "public" not in str(error).lower() and "visibility" not in str(error).lower():
            raise
        return ouro.files.create(visibility="organization", **kwargs)


_FILE_REF = re.compile(
    r"file:([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
    re.IGNORECASE,
)
_ASSET_COMPONENT_BLOCK = re.compile(
    r"```assetComponent\s*(\{.*?\})\s*```",
    re.DOTALL,
)


def _referenced_file_ids(markdown: str) -> list[str]:
    """Extract unique file UUIDs referenced via ``file:<uuid>`` or ``assetComponent``."""
    import json

    found: list[str] = list(_FILE_REF.findall(markdown))
    for match in _ASSET_COMPONENT_BLOCK.finditer(markdown):
        try:
            block = json.loads(match.group(1))
        except Exception:
            continue
        asset_id = block.get("id")
        asset_type = (block.get("assetType") or block.get("asset_type") or "").lower()
        if isinstance(asset_id, str) and UUID.fullmatch(asset_id) and (not asset_type or asset_type == "file"):
            found.append(asset_id)
    return list(dict.fromkeys(uid.lower() for uid in found))


def canonical_web_url(asset) -> str | None:
    """Return a clean ``https://ouro.foundation/...`` URL without doubling prefixes."""
    web_url = getattr(asset, "web_url", None)
    if web_url:
        return web_url
    origin = os.environ.get("OURO_FRONTEND_URL", "https://ouro.foundation").rstrip("/")
    for raw in (getattr(asset, "url", None), getattr(asset, "slug", None)):
        if not raw:
            continue
        cleaned = str(raw).strip()
        if cleaned.startswith(("http://", "https://")):
            return cleaned
        return f"{origin}/{cleaned.lstrip('/')}"
    return None


def publish_post(
    ouro,
    md_path: str | Path,
    *,
    name: str,
    description: str,
    campaign: str,
    org_id: str | None = None,
    team_id: str | None = None,
    visibility: str | None = "public",
):
    """Publish a markdown post and ensure embedded file assets match its visibility.

    Scans ``file:<uuid>`` shorthands and ``assetComponent`` blocks in ``md_path``;
    when ``visibility == "public"``, promotes any non-public referenced file asset
    to ``public`` before creating the post so readers can open every embedded CIF.
    Returns ``(post, canonical_url)``.
    """
    text = Path(md_path).read_text()
    if not org_id or not team_id:
        default_org, default_team = where(campaign)
        org_id = org_id or default_org
        team_id = team_id or default_team

    if visibility == "public":
        for fid in _referenced_file_ids(text):
            try:
                asset = ouro.files.retrieve(fid)
            except Exception:
                continue
            if getattr(asset, "visibility", None) != "public":
                ouro.files.update(fid, visibility="public")

    post = ouro.posts.create(
        name=name,
        description=description,
        content_markdown=text,
        visibility=visibility,
        org_id=org_id,
        team_id=team_id,
    )
    return post, canonical_web_url(post)
