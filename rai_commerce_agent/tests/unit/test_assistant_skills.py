import re

import pytest
from pydantic import ValidationError

from rai_commerce_agent import assistant_skills
from rai_commerce_agent.commerce_agent_shop.phones import digits_tail

SKILLS = {s.name: s for s in assistant_skills.skills()}
FORBIDDEN = re.compile(
    r"phone|customer|store_connection|secret|token|password|key|cost|margin|note|rate", re.I
)


def test_three_skills():
    assert set(SKILLS) == {"shop_orders", "shop_parcel", "shop_products"}


@pytest.mark.parametrize("name", sorted(SKILLS))
def test_no_forbidden_fields_and_company_scoped(name):
    s = SKILLS[name]
    for f in s.fields:
        assert not FORBIDDEN.search(f.name), f.name
    assert s.company_field
    assert s.max_rows <= 5


def test_owner_kinds_and_flags():
    assert SKILLS["shop_orders"].owner == "prospect_phone" and SKILLS["shop_orders"].sensitive
    assert SKILLS["shop_orders"].owner_field == "phone_tail"
    assert SKILLS["shop_parcel"].owner == "prospect_phone" and not SKILLS["shop_parcel"].sensitive
    p = SKILLS["shop_products"]
    assert p.owner == "company" and p.company_field == "rd_company"
    assert ("disabled", "=", 0) in p.forced and ("rai_ai_sellable", "=", 1) in p.forced


@pytest.mark.parametrize("name", sorted(SKILLS))
def test_args_closed(name):
    model = SKILLS[name].args_model
    assert model.model_config.get("extra") == "forbid"
    for bad in ({"company": "X"}, {"doctype": "User"}, {"phone": "0171"}):
        with pytest.raises(ValidationError):
            model(**bad)
    with pytest.raises(ValidationError):
        model(reference="x; drop table")


@pytest.mark.parametrize("phone", ["+8801711111111", "01711111111", "8801711-111111"])
def test_phone_tail_variants(phone):
    expected = "1711111111"
    assert digits_tail(phone) == expected


def test_phone_tail_bangla_digits_and_short():
    # str.isdigit() accepts Bangla digits, so they stay as typed; the tail is still 10 characters.
    assert len(digits_tail("০১৭১১১১১১১১১")) == 10
    assert digits_tail("123") == ""
    assert digits_tail(None) == ""
