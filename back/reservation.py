"""Отмена действующего резерва и перераспределение ожидающих заявок."""

from back.allocation import DistributionResult, OrderResult, redistribute


class RequestNotFoundError(LookupError):
    """Заявки с указанным ID нет в текущем наборе."""


class InvalidReservationError(ValueError):
    """У заявки нет действующего резерва для отмены."""


def cancel_reservation(
    result: DistributionResult, request_id: str
) -> DistributionResult:
    """Отменить резерв, не изменяя исходный result."""
    target = next(
        (row for row in result.orders if row.order.request_id == request_id),
        None,
    )
    if target is None:
        raise RequestNotFoundError(f"Request {request_id!r} was not found")
    if target.status != "reserved":
        raise InvalidReservationError(
            f"Request {request_id!r} has no active reservation"
        )

    available = dict(result.free_stock)
    for material, quantity in target.order.items.items():
        available[material] = available.get(material, 0) + quantity

    pending = [row.order for row in result.orders if row.status == "pending"]
    redistributed = redistribute(pending, available)
    updated_pending = {
        row.order.request_id: row for row in redistributed.orders
    }

    updated_orders = []
    for row in result.orders:
        if row.order.request_id == request_id:
            updated_orders.append(OrderResult(row.order, "cancelled"))
        elif row.status == "pending":
            updated_orders.append(updated_pending[row.order.request_id])
        else:
            updated_orders.append(row)

    return DistributionResult(updated_orders, redistributed.free_stock)