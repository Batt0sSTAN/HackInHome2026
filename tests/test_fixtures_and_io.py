"""Тесты на фикстуры из tests/data и на импорт/экспорт."""
from __future__ import annotations

import importlib.util
import itertools
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).resolve().parent / "data"
sys.path.insert(0, str(ROOT))

_spec = importlib.util.spec_from_file_location("gen", DATA / "generate.py")
gen = importlib.util.module_from_spec(_spec)
sys.modules["gen"] = gen
_spec.loader.exec_module(gen)


@pytest.fixture(scope="session", autouse=True)
def _ensure_data():
    if not (DATA / "demo.json").exists() or not (DATA / "invalid").exists():
        gen.main()


def load(rel: str):
    return json.loads((DATA / rel).read_text(encoding="utf-8"))


try:
    from back.allocation import Request, distribute_materials, redistribute
    HAS_BACKEND = True
except Exception:  # pragma: no cover
    HAS_BACKEND = False

needs_backend = pytest.mark.skipif(not HAS_BACKEND, reason="back.allocation не импортируется")


def _status_of(order_res) -> str:
    s = getattr(order_res, "status", None)
    s = getattr(s, "value", s)
    s = str(s).lower()
    if "reserv" in s:
        return "reserved"
    if "cancel" in s:
        return "cancelled"
    return "waiting"


def _order_id(order_res) -> str:
    if hasattr(order_res, "order") and hasattr(order_res.order, "request_id"):
        return order_res.order.request_id
    if hasattr(order_res, "id"):
        return order_res.id
    return order_res.request_id


class Session:
    """Нормализует DistributionResult к {statuses, deficits, free}."""

    def __init__(self):
        self.dataset = None
        self._result = None
        self._orders_by_id: dict[str, Request] = {}
        self.cancelled: list[str] = []

    def load(self, raw):
        data = gen.parse_and_validate(raw)
        reqs = [Request(r["id"], r["priority"], dict(r["items"])) for r in data["requests"]]
        result = distribute_materials(reqs, dict(data["stock"]))
        self.dataset = data
        self._result = result
        self._orders_by_id = {r["id"]: Request(r["id"], r["priority"], dict(r["items"])) for r in data["requests"]}
        self.cancelled = []

    def cancel(self, rid: str):
        if rid not in self._orders_by_id:
            raise ValueError(f"неизвестная заявка {rid}")
        current_statuses = {
            _order_id(o): ("cancelled" if _order_id(o) in self.cancelled else _status_of(o))
            for o in self._result.orders
        }
        if current_statuses.get(rid) != "reserved":
            raise ValueError(f"нельзя отменить {rid}: нет действующего резерва")

        self.cancelled.append(rid)
        stock_after = dict(self._result.free_stock)
        for code, qty in self._orders_by_id[rid].items.items():
            stock_after[code] = stock_after.get(code, 0) + qty

        kept_reserved = [
            o for o in self._result.orders
            if _order_id(o) not in self.cancelled and _status_of(o) == "reserved"
        ]
        pending_orders = [
            self._orders_by_id[_order_id(o)]
            for o in self._result.orders
            if _order_id(o) not in self.cancelled and _status_of(o) != "reserved"
        ]
        redist_res = redistribute(pending_orders, stock_after)

        merged_orders = list(kept_reserved) + list(redist_res.orders)
        for orig_o in self._result.orders:
            oid = _order_id(orig_o)
            if oid in self.cancelled:
                orig_o.status = "cancelled"
                orig_o.deficit = {}
                merged_orders.append(orig_o)

        self._result.orders = merged_orders
        self._result.free_stock = redist_res.free_stock

    def snapshot(self) -> dict:
        res = self._result
        statuses = {_order_id(o): _status_of(o) for o in res.orders}
        for rid in self.cancelled:
            statuses[rid] = "cancelled"
        deficits = {
            _order_id(o): {c: q for c, q in dict(getattr(o, "deficit", {}) or {}).items() if q}
            for o in res.orders
            if statuses[_order_id(o)] == "waiting"
        }
        free = {c: q for c, q in dict(res.free_stock).items() if q}
        return {
            "statuses": dict(sorted(statuses.items())),
            "deficits": dict(sorted(deficits.items())),
            "free": dict(sorted(free.items())),
        }

    def export(self) -> str:
        return json.dumps(self.snapshot(), ensure_ascii=False)


def run(dataset: dict, cancels=()) -> dict:
    s = Session()
    s.load(json.dumps(dataset))
    for rid in cancels:
        s.cancel(rid)
    return s.snapshot()


VALID_FILES = ["demo.json", "big_500.json"] + [
    f"edge/{p.name}" for p in sorted((DATA / "edge").glob("*.json"))
    if not p.name.endswith(".expected.json")
] if (DATA / "edge").exists() else ["demo.json"]


@pytest.mark.parametrize("rel", sorted(set(VALID_FILES)))
def test_valid_fixtures_pass_validation(rel):
    gen.parse_and_validate((DATA / rel).read_bytes())


def test_demo_equals_open_dataset():
    assert load("demo.json") == gen.DEMO


def test_big_500_respects_limits():
    d = load("big_500.json")
    mats = set(d["stock"]) | {c for r in d["requests"] for c in r["items"]}
    assert len(d["requests"]) == 500
    assert len(mats) <= 100
    assert max(len(r["items"]) for r in d["requests"]) == 20
    assert {r["priority"] for r in d["requests"]} == {1, 2, 3}
    assert all(q >= 0 for q in d["stock"].values())


def test_generator_is_deterministic():
    assert gen.big_500() == gen.big_500()
    assert gen.big_500() == load("big_500.json")


@pytest.mark.parametrize("name", sorted(gen.INVALID_CASES))
def test_invalid_files_rejected_with_reason(name):
    path = DATA / "invalid" / f"{name}.json"
    assert path.exists(), "запустите python tests/data/generate.py"
    with pytest.raises(gen.DatasetError) as exc:
        gen.parse_and_validate(path.read_bytes())
    assert gen.INVALID_CASES[name][1] in str(exc.value)


def test_every_invalid_file_has_a_case():
    on_disk = {p.stem for p in (DATA / "invalid").glob("*.json")}
    assert on_disk == set(gen.INVALID_CASES)


@needs_backend
def test_demo_before_cancel_matches_pdf():
    snap = run(load("demo.json"))
    assert snap["statuses"] == {
        "R101": "reserved", "R102": "waiting", "R103": "reserved", "R104": "reserved"}
    assert snap["deficits"] == {"R102": {"CORD": 2, "ONT": 2}}
    assert snap["free"] == {"ADAPTER": 1, "CORD": 2, "ONT": 2}
    assert snap == load("demo_expected_before.json")


@needs_backend
def test_demo_after_cancel_R101_matches_pdf():
    snap = run(load("demo.json"), ["R101"])
    assert snap["statuses"] == {
        "R101": "cancelled", "R102": "reserved", "R103": "reserved", "R104": "reserved"}
    assert snap["deficits"] == {}
    assert snap["free"] == {"ONT": 1}
    assert snap == load("demo_expected_after_cancel_R101.json")


@needs_backend
def test_cancel_keeps_other_reservations():
    before = run(load("demo.json"))
    after = run(load("demo.json"), ["R101"])
    for rid in ("R103", "R104"):
        assert before["statuses"][rid] == after["statuses"][rid] == "reserved"


@needs_backend
def test_cancel_unknown_or_waiting_request_fails():
    s = Session()
    s.load(json.dumps(load("demo.json")))
    with pytest.raises(Exception):
        s.cancel("R102")
    with pytest.raises(Exception):
        s.cancel("NOPE")


EDGE = sorted(
    p.name[: -len(".json")] for p in (DATA / "edge").glob("*.json")
    if not p.name.endswith(".expected.json")
)


@needs_backend
@pytest.mark.parametrize("name", EDGE)
def test_edge_cases_match_reference(name):
    cancels = gen.edge_cases()[name][1]
    assert run(load(f"edge/{name}.json"), cancels) == load(f"edge/{name}.expected.json")


@needs_backend
def test_tie_broken_by_numeric_id_not_lexicographic():
    st = run(load("edge/tie_numeric_order.json"))["statuses"]
    assert st == {"R9": "reserved", "R10": "waiting", "R100": "waiting"}


@needs_backend
def test_priority_beats_id():
    st = run(load("edge/priority_beats_number.json"))["statuses"]
    assert st == {"R1": "waiting", "R2": "reserved"}


@needs_backend
def test_waiting_request_does_not_block_lower_priority():
    st = run(load("edge/waiting_does_not_block.json"))["statuses"]
    assert st == {"R1": "waiting", "R2": "reserved"}


@needs_backend
def test_no_partial_reserve():
    snap = run(load("edge/no_partial_reserve.json"))
    assert snap["statuses"] == {"R1": "waiting"}
    assert snap["deficits"] == {"R1": {"B": 1}}
    assert snap["free"] == {"A": 5, "B": 1}


@needs_backend
def test_cancel_chain_reallocates_in_priority_order():
    snap = run(load("edge/cancel_chain.json"), ["R1"])
    assert snap["statuses"] == {"R1": "cancelled", "R2": "reserved", "R3": "waiting"}
    assert snap["deficits"] == {"R3": {"A": 2}}
    snap = run(load("edge/cancel_chain.json"), ["R1", "R2"])
    assert snap["statuses"]["R3"] == "reserved"


@needs_backend
def test_big_500_matches_reference_and_invariants():
    data = load("big_500.json")
    snap = run(data)
    assert snap == load("big_500_expected.json")

    by_id = {r["id"]: r for r in data["requests"]}
    used: dict[str, int] = {}
    for rid, st in snap["statuses"].items():
        if st == "reserved":
            for c, q in by_id[rid]["items"].items():
                used[c] = used.get(c, 0) + q
    for c, total in data["stock"].items():
        assert used.get(c, 0) + snap["free"].get(c, 0) == total
    assert all(q >= 0 for q in snap["free"].values())
    for rid, d in snap["deficits"].items():
        assert d and all(q > 0 for q in d.values())


@needs_backend
def test_big_500_cancel_many_keeps_invariants():
    data = load("big_500.json")
    ref = gen.reference_allocate(data)
    reserved = sorted(r for r, s in ref["statuses"].items() if s == "reserved")
    cancels = random.Random(1).sample(reserved, 25)
    assert run(data, cancels) == gen.reference_allocate(data, cancels)


@needs_backend
def test_result_independent_of_input_order():
    data = load("demo.json")
    base = run(data)
    for perm in itertools.permutations(data["requests"]):
        assert run({"stock": data["stock"], "requests": list(perm)}) == base
    big = load("big_500.json")
    shuffled = dict(big, requests=random.Random(7).sample(big["requests"], 500))
    assert run(shuffled) == run(big)


@needs_backend
def test_repeated_run_is_identical():
    d = load("big_500.json")
    assert run(d, ["R0001"] if run(d)["statuses"]["R0001"] == "reserved" else []) == \
           run(d, ["R0001"] if run(d)["statuses"]["R0001"] == "reserved" else [])


@needs_backend
@pytest.mark.parametrize("bad", sorted(gen.INVALID_CASES)[:6])
def test_failed_import_keeps_previous_dataset(bad):
    s = Session()
    s.load(json.dumps(load("demo.json")))
    before = s.snapshot()
    with pytest.raises(Exception):
        s.load((DATA / "invalid" / f"{bad}.json").read_bytes())
    assert s.snapshot() == before


@needs_backend
def test_export_is_valid_utf8_json_matching_reference():
    s = Session()
    s.load(json.dumps(load("demo.json"), ensure_ascii=False))
    s.cancel("R101")
    raw = s.export().encode("utf-8")
    assert json.loads(raw.decode("utf-8")) == load("demo_expected_after_cancel_R101.json")
