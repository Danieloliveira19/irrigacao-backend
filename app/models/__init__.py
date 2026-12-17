"""
Importa todos os models para que o SQLAlchemy e o Alembic conheçam
todas as tabelas (Base.metadata).
"""

from app.models.user import User  # noqa: F401
from app.models.plant_catalog import PlantCatalog  # noqa: F401
from app.models.plant_stage_template import PlantStageTemplate  # noqa: F401
from app.models.plant import Plant  # noqa: F401
from app.models.property import Property  # noqa: F401
from app.models.irrigation_zone import IrrigationZone  # noqa: F401
from app.models.device import Device  # noqa: F401
from app.models.user_plant import UserPlant  # noqa: F401
from app.models.irrigation_rule import IrrigationRule  # noqa: F401
from app.models.sensor import Sensor, SensorReading  # noqa: F401
from app.models.irrigation_event import IrrigationEvent  # noqa: F401
from app.models.weather_forecast import WeatherForecast  # noqa: F401
from app.models.designer_project import DesignerLink, DesignerProject  # noqa: F401
from app.models.farm_simulation import FarmSimulation  # noqa: F401
