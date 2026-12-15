from rai_commerce_agent.commerce_agent_shop.catalog import (
    IN_STOCK,
    NO_STOCK_RECORD,
    OUT_OF_STOCK,
    available_quantity,
)


def test_item_with_no_stock_record_is_unavailable():
    assert available_quantity(None, 0, 0) == (0.0, NO_STOCK_RECORD)


def test_in_stock_subtracts_reservations_and_buffer():
    assert available_quantity(10, 3, 2) == (5.0, IN_STOCK)


def test_never_negative_and_zero_is_out_of_stock():
    assert available_quantity(2, 5, 0) == (0.0, OUT_OF_STOCK)
    assert available_quantity(0, 0, 0) == (0.0, OUT_OF_STOCK)
    assert available_quantity(5, 0, 5) == (0.0, OUT_OF_STOCK)
