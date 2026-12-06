import requests
import pandas as pd

API_URL = "http://127.0.0.1:8000"

def get_health():
    try:
        response = requests.get(f"{API_URL}/api/health", timeout=2)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException:
        return None


def get_state():
    try:
        response = requests.get(f"{API_URL}/api/state", timeout=5)
        if response.status_code == 409:
            return None
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        return {"error": f"Не удалось получить состояние: {e}"}


def cancel_request(request_id):
    try:
        response = requests.post(f"{API_URL}/api/requests/{request_id}/cancel", timeout=5)
        if response.status_code == 404:
            return {"error": "Заявка не найдена"}
        if response.status_code == 409:
            return {"error": "Нет набора или резерва"}
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        return {"error": str(e)}

def _api_error(response):
    try:
        body = response.json()
        if isinstance(body, dict) and body.get("detail"):
            return str(body["detail"])
    except ValueError:
        pass
    return response.text or f"HTTP {response.status_code}"

def import_file(uploaded_file):
    try:
        response = requests.post(
            f"{API_URL}/api/import",
            files={
                "file": (
                    uploaded_file.name,
                    uploaded_file.getvalue(),
                    "application/json",
                )
            },
            timeout=30,
        )
        if response.status_code != 200:
            return {"error": _api_error(response)}
        return response.json()
    except requests.exceptions.RequestException as exc:
        return {"error": f"Не удалось загрузить файл: {exc}"}

def export_file():
    try:
        response = requests.get(f"{API_URL}/api/export", timeout=30)
        if response.status_code != 200:
            return {"error": _api_error(response)}
        return response.content  # Возвращаем байты, а не JSON!
    except requests.exceptions.RequestException as exc:
        return {"error": f"Не удалось скачать результат: {exc}"}


def to_tables(api_data):
    if not api_data:
        df_req = pd.DataFrame(columns=["ID", "Приоритет", "Статус", "Дефицит", "_raw_status"])
        df_stock = pd.DataFrame(columns=["Материал", "Количество"])
        return df_req, df_stock

    status_map = {"reserved": "Обеспечена", "pending": "Ожидает", "cancelled": "Отменена"}

    rows = []
    for req in api_data.get("requests", []):
        deficit_str = "-"
        if req.get("deficits"):
            deficit_str = ", ".join([f"{m}: {q}" for m, q in req["deficits"].items()])

        rows.append({
            "ID": req["id"],
            "Приоритет": req["priority"],
            "Статус": status_map.get(req["status"], req["status"]),
            "Дефицит": deficit_str,
            "_raw_status": req["status"]
        })
    df_req = pd.DataFrame(rows, columns=["ID", "Приоритет", "Статус", "Дефицит", "_raw_status"])

    df_stock = pd.DataFrame(
        [
            {"Материал": k, "Количество": v}
            for k, v in api_data.get("free_stock", {}).items()
        ],
        columns=["Материал", "Количество"]
    )
    return df_req, df_stock