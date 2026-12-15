from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database.base import Base


class PlantStageTemplate(Base):
    __tablename__ = "plant_stage_templates"

    __table_args__ = (
        UniqueConstraint(
            "plant_catalog_id",
            "stage",
            name="uq_template_catalog_stage",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    plant_catalog_id = Column(
        Integer,
        ForeignKey("plant_catalog.id"),
        nullable=False,
    )

    # Códigos de fase (cada cultura usa os seus):
    # GERMINATION, TRANSPLANT, VEGETATIVE, HEAD_FORMATION,
    # ROOT_DEVELOPMENT, FLOWERING, FRUITING, HARVEST
    stage = Column(String, nullable=False)

    # Ordem da fase no ciclo (1, 2, 3...)
    stage_order = Column(Integer, nullable=True)

    description = Column(String, nullable=True)

    # Irrigar abaixo deste % do sensor (calculado para solo médio + gotejamento)
    threshold_percent = Column(Float, nullable=False)

    duration_minutes = Column(Integer, nullable=False)

    min_interval_minutes = Column(Integer, nullable=False)

    recommended_volume_liters = Column(
        Float,
        nullable=False,
        default=2.0,
    )

    # ===== Dados agronômicos (app/data/stage_templates.json) =====
    # Duração aproximada da fase (dias)
    days = Column(Integer, nullable=True)

    # Coeficiente de cultura (FAO-56) para ETc = ETo x Kc
    kc = Column(Float, nullable=True)

    # Profundidade efetiva das raízes (cm)
    root_depth_cm = Column(Float, nullable=True)

    # Irrigar quando a água disponível cair abaixo deste % (gotejamento)
    threshold_ad_percent = Column(Float, nullable=True)

    # Alvo da irrigação em % de água disponível (100 = capacidade de campo)
    target_ad_percent = Column(Float, nullable=True)

    # Alvo em % do sensor (solo médio)
    target_percent = Column(Float, nullable=True)

    # Baixa / Média / Alta / Muito alta
    sensitivity = Column(String, nullable=True)

    notes = Column(String, nullable=True)

    plant_catalog = relationship(
        "PlantCatalog",
        back_populates="stage_templates",
    )