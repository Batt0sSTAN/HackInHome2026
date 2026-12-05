import pathlib, json, re
from pydantic import BaseModel, field_validator, ValidationError
from pydantic_core import from_json
from dataclasses import asdict
class stock(BaseModel):
    stock:dict[str, int]

    @field_validator('stock', mode='before')
    def validate_stock(cls, stock):
        for item in stock:
            if not isinstance(stock[item], int):
                raise ValueError('invalid item quantity.\n\
                item quantity must be type integer.\n')
            if not isinstance(item, str):
                raise ValueError('invalid item name.\n\
                item name must be type string.\n')
        return stock


class request(BaseModel):
    id: str
    priority: int
    status: str= None
    items: dict[str, int]

    @field_validator('id', mode='before')
    def validate_id(cls, id):
        if re.fullmatch(r"R[0-9]+", id):
            return id
        else:
            raise ValueError('invalid ID.\n\
        ID must match template R(number).\n\
        example: R102, R111, R5')

    @field_validator('priority', mode='before')
    def validate_priority(cls, pri):
        if isinstance(pri, int):
            return pri
        else:
            raise ValueError('invalid priority')

    @field_validator('status', mode='before')
    def validate_status(cls, status):
        if status is None:
            return None
        if isinstance(status, str) and status in {"pending", "cancelled", "reserved"}:
            return status
        raise ValueError('invalid status value.\n\
        status must be pending, reserved, cancelled or null')
    
    def validate_status_preexport():
        if status is None:
            raise ValueError('status must be pending, \
        cancelled or reserved in order to save data as json file.')
        return 0
    
    @field_validator('items', mode='before')
    def validate_items(cls, items):
        for item in items:
            if not isinstance(items[item], int):
                raise ValueError('invalid item quantity.\n\
                item quantity must be type integer.\n')
            if not isinstance(item, str):
                raise ValueError('invalid item name.\n\
                item name must be type string.\n')
        return items



def importfromfile(file):
    
    with open(file, 'r', encoding='utf-8') as f:
        try:
            data = json.load(f)
            stock_obj = stock(stock=data['stock'])
            requests_obj= [request.model_validate(req) for req in data['requests']]

            
        except json.JSONDecodeError as exc:
            raise ValueError("invalid JSON")# from exc
        except OSError as exc:
            raise ValueError("cannot read file") #from exc
        except UnicodeDecodeError as exc:
            raise ValueError("file must be UTF-8") #from exc
        except ValidationError as exc:
           raise ValueError("invalid request") #from exc
        
    return [stock_obj, requests_obj]


def export(stock, requests):
    for req in requests:
        if not req.status in {"pending", "cancelled", "reserved"}:
            raise ValueError('status must be pending, cancelled or reserved for the request to be valid for JSON ')
            
    with open('exportedjson.json', 'w') as f:
        req_list=[vars(req) for req in requests]
        req_dict={"requests":req_list}
        
        print(type(req_dict))
        json.dump({"requests":req_list, "free_stock":vars(stock)['stock']}, f, indent=2)


        











    
