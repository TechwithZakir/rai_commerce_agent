from rai_commerce_agent.commerce_agent_shop.stores.sheet import SheetAdapter, parse_csv

GOOD = "item_code,item_name,price,aliases\nSKU1,Blue Shirt,1200,শার্ট|tee\nSKU2,Red Cap,350.50,\n"


def test_good_file_parses_with_aliases():
    result = parse_csv(GOOD)
    assert not result.problems
    first = result.products[0][1]
    assert (first.item_code, first.price, first.aliases) == ("SKU1", 1200.0, ("শার্ট", "tee"))
    assert result.products[1][1].price == 350.5


def test_missing_required_column_rejects_the_file():
    result = parse_csv("item_code,item_name\nSKU1,Shirt\n")
    assert result.products == []
    assert "price" in result.problems[0].problem


def test_bad_rows_are_reported_with_row_numbers_and_good_rows_survive():
    text = (
        "item_code,item_name,price\n"
        "SKU1,Shirt,100\n"  # row 2 good
        ",NoCode,100\n"  # row 3
        "SKU3,,100\n"  # row 4
        "SKU4,Cap,abc\n"  # row 5
        "SKU5,Cap,-5\n"  # row 6
        "SKU1,Again,100\n"  # row 7 duplicate of row 2
        "SKU6,Hat,nan\n"  # row 8
    )
    result = parse_csv(text)
    assert [row for row, _ in result.products] == [2]
    assert {p.row for p in result.problems} == {3, 4, 5, 6, 7, 8}
    assert "repeats row 2" in next(p.problem for p in result.problems if p.row == 7)


def test_blank_lines_and_bom_are_tolerated():
    result = parse_csv("﻿item_code,item_name,price\n\nSKU1,Shirt,10\n\n")
    assert len(result.products) == 1 and not result.problems


def test_sheet_adapter_has_no_stock():
    adapter = SheetAdapter(GOOD)
    assert len(adapter.pull_products()) == 2
    assert adapter.pull_stock() == []


def test_price_with_thousands_separator():
    assert parse_csv('item_code,item_name,price\nSKU1,Shirt,"1,200"\n').products[0][1].price == 1200.0
