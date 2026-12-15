import frappe
import pytest

from rai_commerce_agent.commerce_agent_tenancy import context
from rai_commerce_agent.commerce_agent_tenancy.context import (
    TenantNotSet,
    clear_tenant,
    enqueue_for_tenant,
    get_tenant,
    set_tenant,
    tenant_context,
    tenant_job,
)


@pytest.fixture(autouse=True)
def _clean():
    clear_tenant()
    frappe.session.user = "Guest"
    yield
    clear_tenant()


def test_get_tenant_without_context_fails_loudly():
    with pytest.raises(TenantNotSet):
        get_tenant()


def test_administrator_without_context_fails():
    frappe.session.user = "Administrator"
    with pytest.raises(TenantNotSet):
        get_tenant()


def test_set_and_get_tenant():
    set_tenant("Shop A")
    assert get_tenant() == "Shop A"


@pytest.mark.parametrize("bad", [None, "", 5])
def test_set_tenant_rejects_missing_company(bad):
    with pytest.raises(TenantNotSet):
        set_tenant(bad)


def test_set_tenant_rejects_unknown_company(monkeypatch):
    monkeypatch.setattr(frappe.db, "exists", lambda *a, **k: False)
    with pytest.raises(TenantNotSet):
        set_tenant("Ghost Ltd")


def test_tenant_context_restores_previous():
    set_tenant("Shop A")
    with tenant_context("Shop B"):
        assert get_tenant() == "Shop B"
    assert get_tenant() == "Shop A"


def test_tenant_job_without_company_fails():
    @tenant_job
    def job():
        return get_tenant()

    with pytest.raises(TenantNotSet):
        job()
    with pytest.raises(TenantNotSet):
        job(company="")


def test_tenant_job_sets_and_clears_tenant():
    @tenant_job
    def job(x):
        return (x, get_tenant())

    assert job(1, company="Shop A") == (1, "Shop A")
    with pytest.raises(TenantNotSet):
        get_tenant()


def test_jobs_for_two_tenants_do_not_bleed():
    @tenant_job
    def job():
        return get_tenant()

    assert [job(company="Shop A"), job(company="Shop B"), job(company="Shop A")] == [
        "Shop A",
        "Shop B",
        "Shop A",
    ]


def test_enqueue_requires_company():
    with pytest.raises(TenantNotSet):
        enqueue_for_tenant("x.y.z", "")
    assert enqueue_for_tenant("x.y.z", "Shop A", queue="long")[2]["company"] == "Shop A"


def test_module_exposes_no_default_company():
    assert not hasattr(context, "DEFAULT_COMPANY")
