import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import json
import pandas as pd
from back.allocation import Request, Stock, distribute_materials
from back.reservation import cancel_reservation


def load_and_parse(file):
    data = json.load(file)

    stock = Stock(data['stock'])
    requests = [Request(r['id'], r['priority'], r['items']) for r in data['requests']]

    return requests, stock


def get_tables(requests, stock_obj):

    result = distribute_materials(requests, stock_obj.items)

    status_map = {"reserved": "Обеспечена", "pending": "Ожидает", "cancelled": "Отменена"}

    rows = []
    for res in result.orders:
        deficit_str = "-"
        if res.deficit:
            deficit_str = ", ".join([f"{m}: {q}" for m, q in res.deficit.items()])

        rows.append({
            "ID": res.order.request_id,
            "Приоритет": res.order.priority,
            "Статус": status_map.get(res.status, res.status),
            "Дефицит": deficit_str,

            "_raw_status": res.status
        })

    df_requests = pd.DataFrame(rows)

    df_stock = pd.DataFrame([
        {"Материал": k, "Количество": v} for k, v in result.free_stock.items()
    ])

    return result, df_requests, df_stock


def cancel_and_redistribute(result, request_id):
    return cancel_reservation(result, request_id)