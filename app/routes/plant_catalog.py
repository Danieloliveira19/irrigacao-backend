from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.models.plant_stage_template import PlantStageTemplate
from app.database.deps import get_db
from app.models.plant_catalog import PlantCatalog
from app.schemas.plant_catalog import CatalogPlantOut

router = APIRouter(
    prefix="/plants/catalog",
    tags=["Plant Catalog"]
)


@router.get("/", response_model=list[CatalogPlantOut])
def list_catalog(db: Session = Depends(get_db)):
    return db.query(PlantCatalog).all()


@router.post("/seed", response_model=dict)
def seed_catalog(db: Session = Depends(get_db)):

    if db.query(PlantCatalog).count() > 0:
        return {
            "ok": True,
            "message": "Catalog already seeded"
        }

    items = [

        PlantCatalog(
            name="Alface",
            description="Folhosa de ciclo curto com alta necessidade hídrica.",
            water_requirement="Alta",
            default_threshold_percent=35.0,
            default_duration_minutes=15,
            default_volume_liters=2.0
        ),

        PlantCatalog(
            name="Tomate",
            description="Necessita irrigação frequente principalmente durante frutificação.",
            water_requirement="Média-Alta",
            default_threshold_percent=40.0,
            default_duration_minutes=25,
            default_volume_liters=5.0
        ),

        PlantCatalog(
            name="Pepino",
            description="Sensível à falta de água durante produção.",
            water_requirement="Alta",
            default_threshold_percent=40.0,
            default_duration_minutes=20,
            default_volume_liters=4.0
        ),

        PlantCatalog(
            name="Morango",
            description="Necessita solo constantemente úmido sem encharcamento.",
            water_requirement="Média",
            default_threshold_percent=45.0,
            default_duration_minutes=15,
            default_volume_liters=2.5
        ),

        PlantCatalog(
            name="Rúcula",
            description="Folhosa de crescimento rápido.",
            water_requirement="Alta",
            default_threshold_percent=35.0,
            default_duration_minutes=15,
            default_volume_liters=2.0
        ),

        PlantCatalog(
            name="Couve",
            description="Necessita irrigação regular para boa produção.",
            water_requirement="Média",
            default_threshold_percent=35.0,
            default_duration_minutes=20,
            default_volume_liters=3.0
        ),

        PlantCatalog(
            name="Manjericão",
            description="Planta aromática que prefere solo levemente úmido.",
            water_requirement="Média",
            default_threshold_percent=30.0,
            default_duration_minutes=15,
            default_volume_liters=1.5
        ),
    ]

    db.add_all(items)
    db.commit()

    return {
        "ok": True,
        "seeded": len(items)
    }

@router.post("/seed-stages", response_model=dict)
def seed_stages(db: Session = Depends(get_db)):

    if db.query(PlantStageTemplate).count() > 0:
        return {
            "ok": True,
            "message": "Stages already seeded"
        }

    plants = db.query(PlantCatalog).all()

    for plant in plants:

        stages = []

        if plant.name == "Alface":
            stages = [
                ("GERMINATION", "Germinação", 70, 10, 720, 0.5),
                ("SEEDLING", "Muda", 65, 10, 720, 1.0),
                ("VEGETATIVE", "Crescimento Vegetativo", 60, 15, 720, 2.0),
                ("HARVEST", "Colheita", 55, 15, 1440, 2.0),
            ]

        elif plant.name == "Tomate":
            stages = [
                ("GERMINATION", "Germinação", 75, 10, 720, 0.5),
                ("SEEDLING", "Muda", 70, 15, 720, 1.5),
                ("VEGETATIVE", "Crescimento Vegetativo", 65, 20, 720, 3.0),
                ("FLOWERING", "Floração", 65, 25, 720, 4.0),
                ("FRUITING", "Frutificação", 60, 25, 1440, 5.0),
            ]

        elif plant.name == "Pepino":
            stages = [
                ("GERMINATION", "Germinação", 75, 10, 720, 0.5),
                ("SEEDLING", "Muda", 70, 15, 720, 2.0),
                ("VEGETATIVE", "Crescimento Vegetativo", 65, 20, 720, 4.0),
                ("FLOWERING", "Floração", 60, 20, 720, 5.0),
                ("FRUITING", "Produção", 60, 25, 1440, 6.0),
            ]

        elif plant.name == "Morango":
            stages = [
                ("SEEDLING", "Muda", 70, 10, 720, 1.0),
                ("VEGETATIVE", "Crescimento Vegetativo", 65, 15, 720, 2.0),
                ("FLOWERING", "Floração", 60, 15, 720, 2.5),
                ("FRUITING", "Produção", 60, 15, 1440, 3.0),
            ]

        elif plant.name == "Rúcula":
            stages = [
                ("GERMINATION", "Germinação", 70, 10, 720, 0.5),
                ("VEGETATIVE", "Crescimento Vegetativo", 60, 15, 720, 2.0),
                ("HARVEST", "Colheita", 55, 15, 1440, 2.0),
            ]

        elif plant.name == "Couve":
            stages = [
                ("SEEDLING", "Muda", 65, 15, 720, 1.5),
                ("VEGETATIVE", "Crescimento Vegetativo", 60, 20, 720, 3.0),
                ("HARVEST", "Produção", 55, 20, 1440, 4.0),
            ]

        elif plant.name == "Manjericão":
            stages = [
                ("SEEDLING", "Muda", 65, 10, 720, 0.5),
                ("VEGETATIVE", "Crescimento Vegetativo", 55, 15, 720, 1.0),
                ("HARVEST", "Colheita", 50, 15, 1440, 1.0),
            ]

        for (
            stage,
            description,
            threshold,
            duration,
            interval,
            volume,
        ) in stages:

            db.add(
                PlantStageTemplate(
                    plant_catalog_id=plant.id,
                    stage=stage,
                    description=description,
                    threshold_percent=threshold,
                    duration_minutes=duration,
                    min_interval_minutes=interval,
                    recommended_volume_liters=volume,
                )
            )

    db.commit()

    return {
        "ok": True,
        "message": "Stages seeded successfully"
    }