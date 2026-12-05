from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import FastAPI, File, HTTPException, Response

from back.allocation import DistributionResult, Request, distribute_materials
from back.json_io import export, importfromfile
from back.reservation import (
    InvalidReservationError,
    RequestNotFoundError,
    cancel_reservation,
)
from back.state import StateNotLoadedError, store

app = FastAPI(
    title="Material Reservation API",
    version="1.0.0",
)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "message": "Backend is running"}


def serialize_state(result: DistributionResult) -> dict:
    """Преобразовать результат алгоритма в формат ответа API."""
    return {
        "requests": [
            {
                "id": row.order.request_id,
                "priority": row.order.priority,
                "items": row.order.items,
                "status": row.status,
                "deficits": row.deficit,
            }
            for row in result.orders
        ],
        "free_stock": result.free_stock,
    }


@app.get("/api/state")
def get_state():
    """Вернуть текущие заявки и свободные остатки."""
    result = store.get_state()
    if result is None:
        raise HTTPException(status_code=409, detail="No data has been imported")
    return serialize_state(result)


@app.post("/api/import")
def import_file(file: bytes = File(...)):
    """Загрузить файл, распределить материалы и сохранить новый набор."""
    with NamedTemporaryFile(suffix=".json", delete=False) as temporary_file:
        temporary_file.write(file)
        temporary_path = Path(temporary_file.name)

    try:
        stock_obj, requests_obj = importfromfile(temporary_path)
        requests = [
            Request(row.id, row.priority, dict(row.items))
            for row in requests_obj
        ]
        result = distribute_materials(requests, stock_obj.stock)
        store.set_state(result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        temporary_path.unlink(missing_ok=True)

    return serialize_state(result)


@app.get("/api/export")
def export_file():
    """Скачать текущий результат в JSON."""
    result = store.get_state()
    if result is None:
        raise HTTPException(status_code=409, detail="No data has been imported")
    return Response(
        content=export(serialize_state(result)),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="result.json"'},
    )


@app.post("/api/requests/{request_id}/cancel")
def cancel_request(request_id: str):
    """Отменить резерв и вернуть обновлённое состояние."""
    try:
        result = store.update_state(
            lambda current: cancel_reservation(current, request_id)
        )
    except StateNotLoadedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RequestNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidReservationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return serialize_state(result)