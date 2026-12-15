from pydantic import BaseModel, ConfigDict

class PlantCreate(BaseModel):
    name: str
    category: str

class PlantResponse(BaseModel):
    # permite converter SQLAlchemy -> Pydantic
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str

