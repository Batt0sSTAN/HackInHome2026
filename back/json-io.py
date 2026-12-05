from pydantic import BaseModel, field_validator

class stock(BaseModel):
    stock:dict[str, int]

class request(BaseModel):
    id: str
    priority: int
    status: str= None
    items: dict[str, int]

