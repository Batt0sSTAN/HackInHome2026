import pathlib, json, re
#import json
#import re
from pydantic import BaseModel, field_validator, ValidationError
from pydantic_core import from_json

class stock(BaseModel):
    stock:dict[str, int]

    @field_validator('stock', mode='before')
    def validate_stock(cls, stock):
        for item in stock:
            if not isinstance(items[item], int):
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
        if re.match(r"R[0-9]+", id):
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
        if re.match(R"pending|cancelled|reserved|None", status, re.IGNORECASE):
            return status
        raise ValueError('invalid status value.\n')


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
    f = open(file)
    
    try:
        data = json.load(f)
        stock = data['stock']
        requests = data['requests']#[request(req) for req in data['requests']]
        
    except json.JSONDecodeError as e:
        print("error: ", e)
    except ValidationError as e:
        print("error: ", e)
    
    f.close()
    return [stock, requests]



def export(stock, requests):
    with open('exportedjson.json', 'w') as f:
        json.dump({"stock":stock, "requests":requests}, f, indent=2)
    

    


jsons = importfromfile('demo.json')
#jsons = importfromfile('burmalda_valid.json')
try:
    print(jsons[0], '\n')
    for i in range(10):
        print(jsons[1][i], '\n')
except:
    print(jsons)


export(jsons[0], jsons[1])












    
