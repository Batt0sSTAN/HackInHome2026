import json, re
from pydantic import BaseModel, field_validator, ValidationError


class stock(BaseModel):
    stock:dict[str, int]

    @field_validator('stock', mode='before')
    def validate_stock(cls, stock):
        if not isinstance(stock, dict):
            raise ValueError('stock must be an object')
        if len(stock) > 100:
            raise ValueError('stock must contain at most 100 materials')
        for item in stock:
            if not isinstance(item, str) or not item:
                raise ValueError('item name must be a non-empty string')
            if type(stock[item]) is not int or stock[item] < 0:
                raise ValueError('item quantity must be a non-negative integer')
        return stock


class request(BaseModel):
    id: str
    priority: int
    status: str | None = None
    items: dict[str, int]

    @field_validator('id', mode='before')
    def validate_id(cls, id):
        if isinstance(id, str) and re.fullmatch(r"R[0-9]+", id):
            return id
        else:
            raise ValueError('invalid ID.\n\
        ID must match template R(number).\n\
        example: R102, R111, R5')

    @field_validator('priority', mode='before')
    def validate_priority(cls, pri):
        if type(pri) is int and pri in {1, 2, 3}:
            return pri
        else:
            raise ValueError('invalid priority')

    @field_validator('status', mode='before')
    def validate_status(cls, status):
        if status is None:
            return None
        if isinstance(status, str) and status in {"waiting", "pending", "cancelled", "reserved"}:
            return status
        raise ValueError('invalid status value.\n\
        status must be waiting, pending, reserved, cancelled or null')

    @field_validator('items', mode='before')
    def validate_items(cls, items):
        if not isinstance(items, dict):
            raise ValueError('items must be an object')
        if len(items) > 20:
            raise ValueError('items must contain at most 20 materials')
        for item in items:
            if not isinstance(item, str) or not item:
                raise ValueError('item name must be a non-empty string')
            if type(items[item]) is not int or items[item] < 0:
                raise ValueError('item quantity must be a non-negative integer')
        return items


def importfromfile(file):
    try:
        with open(file, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise ValueError("invalid JSON") from exc
    except OSError as exc:
        raise ValueError("cannot read file") from exc
    except UnicodeDecodeError as exc:
        raise ValueError("file must be UTF-8") from exc

    if not isinstance(data, dict) or 'stock' not in data or 'requests' not in data:
        raise ValueError('file must contain stock and requests')
    if not isinstance(data['requests'], list):
        raise ValueError('requests must be a list')
    if len(data['requests']) > 500:
        raise ValueError('requests must contain at most 500 entries')

    try:
        stock_obj = stock(stock=data['stock'])
        requests_obj = [request.model_validate(req) for req in data['requests']]
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc

    ids = [req.id for req in requests_obj]
    if len(ids) != len(set(ids)):
        raise ValueError('request IDs must be unique')
    materials = set(stock_obj.stock)
    for req in requests_obj:
        materials.update(req.items)
    if len(materials) > 100:
        raise ValueError('there must be at most 100 materials')

    return [stock_obj, requests_obj]


def export(state):
    req_list = []
    for req in state['requests']:
        status = req['status']
        if status == 'pending':
            status = 'waiting'
        if status not in {'waiting', 'cancelled', 'reserved'}:
            raise ValueError('status must be waiting, cancelled or reserved for export')
        req_list.append({
            'id': req['id'],
            'status': status,
            'shortages': req['deficits'],
        })

    req_list.sort(key=lambda req: int(req['id'][1:]))
    data = {'requests': req_list, 'free_stock': state['free_stock']}
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')