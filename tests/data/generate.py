#!/usr/bin/env python3
"""Генерация тестовых данных для кейса «Резерв материалов для монтажных заявок».

Запуск из корня репозитория:  python tests/data/generate.py

Создаёт в tests/data/:
  demo.json                          открытый набор из задания
  demo_expected_before.json          эталон: состояние после загрузки
  demo_expected_after_cancel_R101.json  эталон: после отмены R101
  big_500.json (+ _expected.json)    500 заявок, до 100 материалов, до 20 позиций
  edge/<name>.json (+ .expected.json) граничные случаи
  invalid/<name>.json                битые файлы (см. INVALID_CASES)

reference_allocate() — независимая эталонная реализация правил из PDF:
  1) сортировка (priority, числовая часть номера заявки);
  2) резерв только на всю заявку, нехватка одной позиции -> заявка ждёт;
  3) ждущая заявка НЕ блокирует следующие (в демо R104 получает резерв при ждущей R102);
  4) отмена возвращает материалы и повторно проходит по ждущим в том же порядке.
Правила 1 и 3 проверены на demo.json (совпадает с описанием демонстрации в PDF).
Формат эталона (statuses/deficits/free) — наше допущение: сверьте с приложением
«Правила и формат данных» и поправьте snapshot() при необходимости.
"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent

MAX_REQUESTS, MAX_MATERIALS, MAX_ITEMS = 500, 100, 20
PRIORITIES = (1, 2, 3)


class DatasetError(ValueError):
    """Ошибка валидации входного набора; текст содержит причину."""


# ----------------------------------------------------------------- валидация
def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def parse_and_validate(raw: bytes | str) -> dict:
    if isinstance(raw, bytes):
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise DatasetError(f"файл не в кодировке UTF-8: {e}") from e
    if not raw.strip():
        raise DatasetError("файл пуст")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise DatasetError(f"некорректный JSON: {e}") from e
    return validate_dataset(data)


def validate_dataset(data) -> dict:
    if not isinstance(data, dict):
        raise DatasetError("корень должен быть объектом")
    for key in ("stock", "requests"):
        if key not in data:
            raise DatasetError(f"отсутствует поле {key}")
    stock, reqs = data["stock"], data["requests"]
    if not isinstance(stock, dict):
        raise DatasetError("stock должен быть объектом")
    if not isinstance(reqs, list):
        raise DatasetError("requests должен быть массивом")
    for code, qty in stock.items():
        if not code:
            raise DatasetError("пустой код материала в stock")
        if not _is_int(qty):
            raise DatasetError(f"остаток {code} не целое число")
        if qty < 0:
            raise DatasetError(f"отрицательный остаток {code}")
    if len(reqs) > MAX_REQUESTS:
        raise DatasetError(f"заявок больше {MAX_REQUESTS}")
    seen, materials = set(), set(stock)
    for r in reqs:
        if not isinstance(r, dict):
            raise DatasetError("заявка должна быть объектом")
        rid = r.get("id")
        if not isinstance(rid, str) or not rid:
            raise DatasetError("у заявки нет строкового id")
        if rid in seen:
            raise DatasetError(f"дубликат id {rid}")
        seen.add(rid)
        if not _is_int(r.get("priority")) or r["priority"] not in PRIORITIES:
            raise DatasetError(f"{rid}: priority должен быть 1, 2 или 3")
        items = r.get("items")
        if not isinstance(items, dict) or not items:
            raise DatasetError(f"{rid}: items должен быть непустым объектом")
        if len(items) > MAX_ITEMS:
            raise DatasetError(f"{rid}: позиций больше {MAX_ITEMS}")
        for code, qty in items.items():
            if not _is_int(qty) or qty <= 0:
                raise DatasetError(f"{rid}: количество {code} должно быть целым > 0")
            materials.add(code)
    if len(materials) > MAX_MATERIALS:
        raise DatasetError(f"материалов больше {MAX_MATERIALS}")
    return data


# ----------------------------------------------------- эталонная реализация
def order_key(req: dict):
    m = re.search(r"\d+", req["id"])
    return (req["priority"], int(m.group()) if m else float("inf"), req["id"])


def _fits(items: dict, free: dict) -> bool:
    return all(free.get(c, 0) >= q for c, q in items.items())


def _take(items: dict, free: dict) -> None:
    for c, q in items.items():
        free[c] = free.get(c, 0) - q


def reference_allocate(dataset: dict, cancelled: list[str] = ()) -> dict:
    """Начальное распределение + последовательные отмены. Возвращает snapshot."""
    validate_dataset(dataset)
    reqs = sorted(dataset["requests"], key=order_key)
    by_id = {r["id"]: r for r in reqs}
    free = dict(dataset["stock"])
    status = {r["id"]: "waiting" for r in reqs}

    def distribute():
        for r in reqs:
            if status[r["id"]] == "waiting" and _fits(r["items"], free):
                _take(r["items"], free)
                status[r["id"]] = "reserved"

    distribute()
    for rid in cancelled:
        if status.get(rid) != "reserved":
            raise ValueError(f"нельзя отменить {rid}: нет действующего резерва")
        for c, q in by_id[rid]["items"].items():
            free[c] = free.get(c, 0) + q
        status[rid] = "cancelled"
        distribute()
    return snapshot(dataset, status, free)


def snapshot(dataset: dict, status: dict, free: dict) -> dict:
    deficits = {}
    for r in dataset["requests"]:
        if status[r["id"]] == "waiting":
            deficits[r["id"]] = {
                c: q - free.get(c, 0) for c, q in r["items"].items() if free.get(c, 0) < q
            }
    return {
        "statuses": dict(sorted(status.items())),
        "deficits": dict(sorted(deficits.items())),
        "free": {c: q for c, q in sorted(free.items()) if q},
    }


# ----------------------------------------------------------------- наборы
def ds(stock: dict, *reqs) -> dict:
    return {
        "stock": stock,
        "requests": [{"id": i, "priority": p, "items": it} for i, p, it in reqs],
    }


def edge_cases() -> dict[str, tuple[dict, list[str]]]:
    """name -> (dataset, список отмен для эталона)."""
    return {
        "empty_requests": (ds({"A": 5}), []),
        "empty_stock": (ds({}, ("R1", 1, {"A": 1})), []),
        "zero_stock_entry": (ds({"A": 0}, ("R1", 1, {"A": 1})), []),
        "exact_fit": (ds({"A": 5, "B": 5}, ("R1", 1, {"A": 5, "B": 5})), []),
        # лексикографически R10 < R100 < R9, по номеру — R9 < R10 < R100
        "tie_numeric_order": (
            ds({"A": 1}, ("R10", 2, {"A": 1}), ("R9", 2, {"A": 1}), ("R100", 2, {"A": 1})),
            [],
        ),
        "priority_beats_number": (
            ds({"A": 1}, ("R1", 3, {"A": 1}), ("R2", 1, {"A": 1})), []
        ),
        "waiting_does_not_block": (
            ds({"A": 2}, ("R1", 1, {"A": 3}), ("R2", 2, {"A": 2})), []
        ),
        "no_partial_reserve": (ds({"A": 5, "B": 1}, ("R1", 1, {"A": 3, "B": 2})), []),
        "skip_then_smaller": (
            ds({"A": 3}, ("R1", 1, {"A": 5}), ("R2", 1, {"A": 2}), ("R3", 1, {"A": 2})),
            [],
        ),
        "max_items_20": (
            ds(
                {f"M{i:02d}": 1 for i in range(20)},
                ("R1", 1, {f"M{i:02d}": 1 for i in range(20)}),
            ),
            [],
        ),
        "cancel_chain": (
            ds({"A": 2}, ("R1", 1, {"A": 2}), ("R2", 2, {"A": 2}), ("R3", 3, {"A": 2})),
            ["R1", "R2"],
        ),
    }


def big_500(seed: int = 20261205) -> dict:
    rnd = random.Random(seed)
    mats = [f"M{i:03d}" for i in range(1, MAX_MATERIALS + 1)]
    stock = {m: rnd.randint(40, 200) for m in mats}
    reqs = []
    for n in range(1, MAX_REQUESTS + 1):
        k = MAX_ITEMS if n % 50 == 0 else rnd.randint(1, 8)
        items = {m: rnd.randint(1, 10) for m in rnd.sample(mats, k)}
        reqs.append({"id": f"R{n:04d}", "priority": rnd.choice(PRIORITIES), "items": items})
    rnd.shuffle(reqs)  # входной порядок не должен влиять на результат
    return {"stock": stock, "requests": reqs}


DEMO = {
    "stock": {"CORD": 6, "ONT": 6, "ADAPTER": 4},
    "requests": [
        {"id": "R104", "priority": 3, "items": {"ADAPTER": 2}},
        {"id": "R102", "priority": 2, "items": {"CORD": 4, "ONT": 4, "ADAPTER": 1}},
        {"id": "R103", "priority": 1, "items": {"CORD": 2, "ONT": 1, "ADAPTER": 1}},
        {"id": "R101", "priority": 2, "items": {"CORD": 2, "ONT": 3}},
    ],
}

# имя файла -> (содержимое: str|bytes, подстрока ожидаемой причины отказа)
INVALID_CASES: dict[str, tuple[str | bytes, str]] = {
    "empty_file": ("", "пуст"),
    "not_json": ("это не json", "JSON"),
    "truncated": ('{"stock": {"A": 1}, "requests": [', "JSON"),
    "trailing_comma": ('{"stock": {"A": 1}, "requests": [],}', "JSON"),
    "single_quotes": ("{'stock': {}, 'requests': []}", "JSON"),
    "invalid_utf8": (b'{"stock": {"\xff\xfe": 1}, "requests": []}', "UTF-8"),
    "root_is_list": ("[]", "объект"),
    "missing_stock": ('{"requests": []}', "stock"),
    "missing_requests": ('{"stock": {}}', "requests"),
    "stock_is_list": ('{"stock": [], "requests": []}', "stock"),
    "requests_is_object": ('{"stock": {}, "requests": {}}', "requests"),
    "negative_stock": ('{"stock": {"A": -1}, "requests": []}', "отрицательный"),
    "float_stock": ('{"stock": {"A": 1.5}, "requests": []}', "целое"),
    "string_stock": ('{"stock": {"A": "5"}, "requests": []}', "целое"),
    "bool_stock": ('{"stock": {"A": true}, "requests": []}', "целое"),
    "duplicate_id": (
        json.dumps(ds({"A": 5}, ("R1", 1, {"A": 1}), ("R1", 2, {"A": 1}))),
        "дубликат",
    ),
    "priority_zero": (json.dumps(ds({"A": 5}, ("R1", 0, {"A": 1}))), "priority"),
    "priority_four": (json.dumps(ds({"A": 5}, ("R1", 4, {"A": 1}))), "priority"),
    "priority_string": (json.dumps(ds({"A": 5}, ("R1", "1", {"A": 1}))), "priority"),
    "qty_zero": (json.dumps(ds({"A": 5}, ("R1", 1, {"A": 0}))), "количество"),
    "qty_negative": (json.dumps(ds({"A": 5}, ("R1", 1, {"A": -2}))), "количество"),
    "qty_float": (json.dumps(ds({"A": 5}, ("R1", 1, {"A": 1.5}))), "количество"),
    "empty_items": (json.dumps(ds({"A": 5}, ("R1", 1, {}))), "items"),
    "items_is_list": (
        '{"stock": {"A": 5}, "requests": [{"id": "R1", "priority": 1, "items": []}]}',
        "items",
    ),
    "no_id": (
        '{"stock": {"A": 5}, "requests": [{"priority": 1, "items": {"A": 1}}]}',
        "id",
    ),
    "too_many_requests": (
        json.dumps(ds({"A": 9999}, *[(f"R{i}", 1, {"A": 1}) for i in range(501)])),
        "заявок больше",
    ),
    "too_many_items": (
        json.dumps(ds({}, ("R1", 1, {f"M{i:02d}": 1 for i in range(21)}))),
        "позиций больше",
    ),
    "too_many_materials": (
        json.dumps({"stock": {f"M{i:03d}": 1 for i in range(101)}, "requests": []}),
        "материалов больше",
    ),
}


# ------------------------------------------------------------------- запись
def _dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    _dump(HERE / "demo.json", DEMO)
    _dump(HERE / "demo_expected_before.json", reference_allocate(DEMO))
    _dump(HERE / "demo_expected_after_cancel_R101.json", reference_allocate(DEMO, ["R101"]))

    big = big_500()
    _dump(HERE / "big_500.json", big)
    _dump(HERE / "big_500_expected.json", reference_allocate(big))

    for name, (data, cancels) in edge_cases().items():
        _dump(HERE / "edge" / f"{name}.json", data)
        _dump(HERE / "edge" / f"{name}.expected.json", reference_allocate(data, cancels))

    inv = HERE / "invalid"
    inv.mkdir(exist_ok=True)
    for name, (content, _reason) in INVALID_CASES.items():
        p = inv / f"{name}.json"
        p.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    print("Готово:", HERE)


if __name__ == "__main__":
    main()
