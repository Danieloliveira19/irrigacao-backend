import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.plant_catalog import PlantCatalog
from app.models.plant_stage_template import PlantStageTemplate
from app.repositories.catalog_repository import CatalogRepository
from app.services import agronomy

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Fase usada para preencher os valores "default_*" da planta no catálogo.
DEFAULT_STAGE = "VEGETATIVE"


def _load_json(name: str) -> list[dict]:
    with open(DATA_DIR / name, "r", encoding="utf-8") as file:
        return json.load(file)


def _join(values) -> str | None:
    if not values:
        return None
    if isinstance(values, str):
        return values
    return " | ".join(values)


class CatalogService:
    """
    O catálogo (culturas e fases) é dado de referência versionado em
    app/data/plant_catalog.json e app/data/stage_templates.json.

    sync_catalog/sync_stages são idempotentes: criam o que falta, atualizam o
    que mudou no JSON e removem fases que saíram do JSON. Podem ser chamados
    quantas vezes quiser.
    """

    def __init__(self, db: Session):
        self.db = db
        self.repository = CatalogRepository(db)

    def list_catalog(self):
        return self.repository.get_all()

    # --------------------------------------------------------
    # Culturas
    # --------------------------------------------------------

    def sync_catalog(self) -> dict:
        plants = _load_json("plant_catalog.json")
        stages = _load_json("stage_templates.json")

        created = updated = 0

        for item in plants:
            default_stage = self._default_stage_for(item["name"], stages)
            defaults = agronomy.compute_stage_rule(
                threshold_ad_percent=default_stage["threshold_ad_percent"],
                target_ad_percent=default_stage.get("target_ad_percent"),
                root_depth_cm=default_stage["root_depth_cm"],
                min_interval_minutes=default_stage["min_interval_minutes"],
                irrigation_system=item.get("default_irrigation_system"),
            )

            values = {
                "scientific_name": item.get("scientific_name"),
                "category": item.get("category"),
                "description": item.get("description"),
                "water_requirement": item.get("water_requirement"),
                "image_url": item.get("image_url"),
                "default_threshold_percent": defaults["threshold_percent"],
                "default_duration_minutes": defaults["duration_minutes"],
                "default_volume_liters": defaults["volume_liters_per_m2"],
                "default_irrigation_system": item.get(
                    "default_irrigation_system", agronomy.DEFAULT_IRRIGATION_SYSTEM
                ),
                "cycle_days": item.get("cycle_days"),
                "critical_phase": item.get("critical_phase"),
                "non_drip_ad_offset": item.get("non_drip_ad_offset"),
                "sources": _join(item.get("sources")),
                "assumptions": _join(item.get("assumptions")),
            }

            plant = self.repository.get_by_name(item["name"])
            if plant is None:
                self.db.add(PlantCatalog(name=item["name"], **values))
                created += 1
            else:
                for key, value in values.items():
                    setattr(plant, key, value)
                updated += 1

        self.db.commit()

        return {"ok": True, "seeded": created, "updated": updated}

    # --------------------------------------------------------
    # Fases
    # --------------------------------------------------------

    def sync_stages(self) -> dict:
        stages = _load_json("stage_templates.json")
        plant_map = {p.name: p for p in self.db.query(PlantCatalog).all()}

        created = updated = removed = 0
        wanted: dict[int, set[str]] = {}

        for item in stages:
            plant = plant_map.get(item["plant"])
            if plant is None:
                continue

            wanted.setdefault(plant.id, set()).add(item["stage"])

            computed = agronomy.compute_stage_rule(
                threshold_ad_percent=item["threshold_ad_percent"],
                target_ad_percent=item.get("target_ad_percent"),
                root_depth_cm=item["root_depth_cm"],
                min_interval_minutes=item["min_interval_minutes"],
                irrigation_system=plant.default_irrigation_system,
            )

            values = {
                "stage_order": item.get("stage_order"),
                "description": item.get("description"),
                "threshold_percent": computed["threshold_percent"],
                "duration_minutes": computed["duration_minutes"],
                "min_interval_minutes": item["min_interval_minutes"],
                "recommended_volume_liters": computed["volume_liters_per_m2"],
                "days": item.get("days"),
                "kc": item.get("kc"),
                "root_depth_cm": item.get("root_depth_cm"),
                "threshold_ad_percent": item["threshold_ad_percent"],
                "target_ad_percent": item.get("target_ad_percent", 100),
                "target_percent": computed["target_percent"],
                "sensitivity": item.get("sensitivity"),
                "notes": item.get("notes"),
            }

            template = (
                self.db.query(PlantStageTemplate)
                .filter(
                    PlantStageTemplate.plant_catalog_id == plant.id,
                    PlantStageTemplate.stage == item["stage"],
                )
                .first()
            )

            if template is None:
                self.db.add(
                    PlantStageTemplate(
                        plant_catalog_id=plant.id,
                        stage=item["stage"],
                        **values,
                    )
                )
                created += 1
            else:
                for key, value in values.items():
                    setattr(template, key, value)
                updated += 1

        # Remove fases antigas que não existem mais no JSON
        for plant_id, codes in wanted.items():
            old = (
                self.db.query(PlantStageTemplate)
                .filter(
                    PlantStageTemplate.plant_catalog_id == plant_id,
                    PlantStageTemplate.stage.notin_(codes),
                )
                .all()
            )
            for template in old:
                self.db.delete(template)
                removed += 1

        self.db.commit()

        return {
            "ok": True,
            "seeded": created,
            "updated": updated,
            "removed": removed,
        }

    def sync_all(self) -> dict:
        return {"catalog": self.sync_catalog(), "stages": self.sync_stages()}

    # Compatibilidade com as rotas antigas
    def seed_catalog(self) -> dict:
        return self.sync_catalog()

    @staticmethod
    def _default_stage_for(plant_name: str, stages: list[dict]) -> dict:
        own = [s for s in stages if s["plant"] == plant_name]
        if not own:
            raise ValueError(f"Cultura sem fases no stage_templates.json: {plant_name}")
        for stage in own:
            if stage["stage"] == DEFAULT_STAGE:
                return stage
        return own[0]
