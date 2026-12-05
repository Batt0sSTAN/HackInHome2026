import pathlib
import json
from pydantic import BaseModel, field_validator
from pydantic_core import from_json

class stock(BaseModel):
    stock:dict[str, int]

class request(BaseModel):
    id: str
    priority: int
    status: str= None
    items: dict[str, int]



def importfromfile(file):
        
    f = open(file)
    data = json.load(f)

    stock = data['stock']
    requests = [request(**req) for req in data['requests']]
    #print(stock)
    #for req in requests:
    #    print(req)
    f.close()
    return [stock, requests]



jsons = importfromfile('demo.json')
print(jsons[0])
