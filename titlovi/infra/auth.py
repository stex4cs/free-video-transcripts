"""Identitet: ko šalje zahtev i kom workspace-u pripada.

Lokalno: uvek jedan korisnik, workspace "local", bez prijave.
SaaS: ovde ide provera sesije/JWT-a (npr. Clerk/Auth0/sopstveni login),
a workspace_id određuje Storage, kvote i naplatu. Rute već pozivaju
current_workspace(), pa se ostatak koda ne menja.
"""
from __future__ import annotations

from dataclasses import dataclass

from flask import current_app, g


@dataclass(frozen=True)
class Identity:
    user_id: str
    workspace_id: str
    plan: str = "local"


LOCAL = Identity(user_id="local", workspace_id="local", plan="local")


def current_identity() -> Identity:
    if "identity" not in g:
        if current_app.config["TITLOVI"].mode == "local":
            g.identity = LOCAL
        else:  # pragma: no cover - SaaS tačka proširenja
            raise PermissionError("Server režim zahteva implementaciju prijave (titlovi/infra/auth.py).")
    return g.identity


def current_workspace() -> str:
    return current_identity().workspace_id
