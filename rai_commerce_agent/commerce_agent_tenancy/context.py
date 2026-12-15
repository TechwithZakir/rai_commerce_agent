"""Tenant context: which Company the current code runs for.

Web requests resolve the Company from the signed-in user's tenant assignment (the platform's
``require_tenant``). Background jobs, webhooks and API-key calls have no such session, so they
must set it explicitly with ``set_tenant`` / ``tenant_context`` or the ``tenant_job`` decorator.
A job that has no company fails loudly instead of running unscoped.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from contextlib import contextmanager

import frappe

_ATTR = "rai_tenant_company"


class TenantNotSet(frappe.PermissionError):
    """No Company is known for this code path."""


def set_tenant(company: str) -> None:
    """Pin the current thread of work to ``company``. It must be a real Company."""
    if not company or not isinstance(company, str):
        raise TenantNotSet("A company is required to set the tenant.")
    if not frappe.db.exists("Company", company):
        raise TenantNotSet(f"Company {company} does not exist.")
    setattr(frappe.local, _ATTR, company)


def clear_tenant() -> None:
    if getattr(frappe.local, _ATTR, None) is not None:
        setattr(frappe.local, _ATTR, None)


def get_tenant() -> str:
    """The pinned Company, else the session user's own Company. Raises ``TenantNotSet`` if neither."""
    company = getattr(frappe.local, _ATTR, None)
    if company:
        return company
    user = frappe.session.user
    if not user or user in ("Guest", "Administrator"):
        raise TenantNotSet("No tenant is set for this request or job.")
    from reckon_saas_platform.tenant_security import require_tenant

    return require_tenant(user=user).company


@contextmanager
def tenant_context(company: str):
    """Run a block as ``company``; the previous context is restored afterwards."""
    previous = getattr(frappe.local, _ATTR, None)
    set_tenant(company)
    try:
        yield company
    finally:
        setattr(frappe.local, _ATTR, previous)


def tenant_job(fn: Callable) -> Callable:
    """Decorator for background jobs. The job must be enqueued with ``company=...``.

    The company is consumed here (the job body reads it with ``get_tenant()``); a call without
    a company raises ``TenantNotSet``.
    """

    @functools.wraps(fn)
    def wrapper(*args, company: str | None = None, **kwargs):
        if not company:
            raise TenantNotSet(f"{fn.__qualname__} was called without a company.")
        with tenant_context(company):
            return fn(*args, **kwargs)

    return wrapper


def queue_name() -> str:
    """The queue for this app's background jobs.

    A custom queue needs its own worker in the bench. Until the owner adds one and sets the site
    config key ``rai_commerce_agent_queue_ready``, jobs go to the standard ``long`` queue so they run.
    """
    from rai_commerce_agent.constants import QUEUE_FALLBACK, QUEUE_NAME

    return QUEUE_NAME if frappe.conf.get("rai_commerce_agent_queue_ready") else QUEUE_FALLBACK


def enqueue_for_tenant(method: str, company: str, **kwargs):
    """``frappe.enqueue`` that always carries the company. ``method`` should be a ``tenant_job``."""
    if not company:
        raise TenantNotSet("A company is required to enqueue a tenant job.")
    return frappe.enqueue(method, company=company, **kwargs)
