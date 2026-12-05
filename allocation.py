class Request:
    def __init__(self, request_id, priority, items):
        self.request_id = request_id
        self.priority = priority
        self.items = items

class Stock:
    def __init__(self, items):
        self.items = items

class OrderResult:
    def __init__(self, order, status):
        self.order = order
        self.status = status
        self.deficit = {}

class DistributionResult:
    def __init__(self, orders, free_stock):
        self.orders = orders
        self.free_stock = free_stock

def _id_key(request_id: str):
    digits = ''.join(ch for ch in request_id if ch.isdigit())
    return (int(digits) if digits else float('inf'), request_id)

def _sort_key(req: Request):
    return (req.priority, _id_key(req.request_id))

def can_full_reserve(items, stock):
    return all(stock.get(m, 0) >= q for m, q in items.items())

def compute_deficit(items, stock):
    return {m: q - stock.get(m, 0) for m, q in items.items() if q > stock.get(m, 0)}

def distribute_materials(requests, stock_items):
    working = dict(stock_items)
    result = []
    for request in sorted(requests, key=_sort_key):
        if can_full_reserve(request.items, working):
            for m, q in request.items.items():
                working[m] = working.get(m, 0) - q
            result.append(OrderResult(request, "reserved"))
        else:
            result.append(OrderResult(request, "pending"))

    for r in result:
        if r.status == "pending":
            r.deficit = compute_deficit(r.order.items, working)

    return DistributionResult(result, working)

def redistribute(pending, stock_items):
    return distribute_materials(pending, stock_items)
