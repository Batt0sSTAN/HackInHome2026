import pathlib
import json
import re
from pydantic import BaseModel, field_validator, ValidationError
from pydantic_core import from_json

class stock(BaseModel):
    stock:dict[str, int]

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
            raise ValueError('invalid ID')
        



def importfromfile(file):
        
    f = open(file)
    data = json.load(f)
    
    try:
        stock = data['stock']
        requests = [request(**req) for req in data['requests']]
        
    except ValidationError as e:
        return e
    
    f.close()
    return [stock, requests]




jsons = importfromfile('demo.json')
try:
    print(jsons[1][0])
except:
    print(jsons)




    
