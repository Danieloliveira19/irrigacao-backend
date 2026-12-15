from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.base import Base


class PlantCatalog(Base):
    __tablename__ = "plant_catalog"

    id = Column(Integer, primary_key=True, index=True)

    # Nome da planta
    name = Column(String, nullable=False, unique=True)

    # Nome científico (opcional)
    scientific_name = Column(String, nullable=True)

    # Categoria
    # Ex.: Folhosa, Frutífera, Hortaliça...
    category = Column(String, nullable=True)

    # Descrição da planta
    description = Column(String, nullable=True)

    # Baixa / Média / Alta
    water_requirement = Column(String, nullable=True)

    # Caminho da imagem
    image_url = Column(String, nullable=True)

    # Configuração padrão
    default_threshold_percent = Column(Float, nullable=False)

    default_duration_minutes = Column(Integer, nullable=False)

    default_volume_liters = Column(Float, nullable=False)

    # ===== Dados agronômicos (app/data/plant_catalog.json) =====
    # Sistema de irrigação padrão (DRIP = gotejamento)
    default_irrigation_system = Column(String, nullable=True)

    # Duração aproximada do ciclo (dias)
    cycle_days = Column(Integer, nullable=True)

    # Fase mais sensível à falta de água
    critical_phase = Column(String, nullable=True)

    # Ajuste da AD de irrigação para aspersão/sulco/manual (pontos, negativo)
    non_drip_ad_offset = Column(Float, nullable=True)

    # Fontes e suposições (texto, separado por " | ")
    sources = Column(String, nullable=True)
    assumptions = Column(String, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relacionamento com as fases
    stage_templates = relationship(
        "PlantStageTemplate",
        back_populates="plant_catalog",
        cascade="all, delete-orphan",
    )