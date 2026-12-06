import pytest
from back.allocation import (
    Request, OrderResult, distribute_materials, redistribute, DistributionResult,
)

def mk(id_, pr, **items):
    return Request(id_, pr, dict(items))

def test_all_available():
    r = distribute_materials([mk("A", 1, CORD=2)], {"CORD": 5})
    assert r.orders[0].status == "reserved"
    assert r.free_stock == {"CORD": 3}

def test_missing_one_position():
    r = distribute_materials([mk("A", 1, CORD=2, ONT=5)], {"CORD": 5, "ONT": 1})
    assert r.orders[0].status == "pending"
    assert r.orders[0].deficit == {"ONT": 4}
    assert r.free_stock == {"CORD": 5, "ONT": 1}

def test_priority_order():
    orders = [mk("B", 3, ADP=1), mk("A", 1, ADP=1), mk("C", 2, ADP=1)]
    r = distribute_materials(orders, {"ADP": 1})
    by = {o.order.request_id: o.status for o in r.orders}
    assert by["A"] == "reserved"
    assert by["C"] == "pending" and by["B"] == "pending"

def test_same_priority_by_id():
    orders = [mk("R102", 2, X=1), mk("R101", 2, X=1)]
    r = distribute_materials(orders, {"X": 1})
    by = {o.order.request_id: o.status for o in r.orders}
    assert by["R101"] == "reserved" and by["R102"] == "pending"

def test_empty_stock():
    r = distribute_materials([mk("A", 1, X=1)], {})
    assert r.orders[0].status == "pending"
    assert r.free_stock == {}

def test_500_orders_perf():
    import time
    orders = [mk(f"R{i}", 1 + (i % 3), X=1) for i in range(500)]
    t = time.perf_counter()
    r = distribute_materials(orders, {"X": 250})
    dt = time.perf_counter() - t
    assert dt < 0.5
    assert sum(o.status == "reserved" for o in r.orders) == 250

def test_idempotent_rerun():
    orders = [mk("R1", 1, X=2), mk("R2", 2, X=2)]
    a = distribute_materials(orders, {"X": 3})
    b = distribute_materials(orders, {"X": 3})
    assert a.free_stock == b.free_stock
    assert [o.status for o in a.orders] == [o.status for o in b.orders]

def test_input_not_mutated():
    stock = {"X": 5}
    distribute_materials([mk("R1", 1, X=2)], stock)
    assert stock == {"X": 5}

def test_redistribute_keeps_reserved():
    stock = {"X": 2}
    first = distribute_materials([mk("R1", 1, X=2), mk("R2", 2, X=2)], stock)
    assert stock == {"X": 2}

    stock_after = dict(first.free_stock)
    stock_after["X"] += 2                            # отмена R1

    pending = [r.order for r in first.orders if r.status == "pending"]
    res = redistribute(pending, stock_after)
    assert res.orders[0].status == "reserved"
    assert res.free_stock == {"X": 0}