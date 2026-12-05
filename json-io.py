from pydantic import BaseModel

class test(BaseModel):
    x: int
    y: str

tt = test(x=1,
          y='bebebe')
to_json = tt.model_dump_json()

print(to_json, type(to_json))
