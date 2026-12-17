"""
Projetos do Irriva Designer 3D (módulo em IrrivaDesigner3D/).

- DesignerProject: o projeto inteiro do editor (JSON versionado pelo próprio
  Designer, campo `schemaVersion`). O backend não interpreta esse JSON; só
  guarda, controla a revisão (para não sobrescrever uma edição mais nova) e
  usa o resumo enviado na publicação.
- DesignerLink: liga um objeto do projeto 3D (id do Designer) ao registro
  criado no Irriva ao publicar (propriedade, setor, planta, dispositivo,
  sensor). Assim, publicar de novo atualiza em vez de duplicar.

Publicar NÃO liga nada: setores, regras e sensores entram desativados e só
são ativados por /designer/projects/{id}/automation, com confirmação.
"""

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.database.base import Base


class DesignerProject(Base):
    __tablename__ = "designer_projects"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    name = Column(String, nullable=False)
    # Versão do formato do Designer (schemaVersion do JSON)
    schema_version = Column(Integer, nullable=False, default=1)
    data = Column(JSON, nullable=False)

    # Sobe a cada gravação. O cliente manda a revisão que tem; se for
    # diferente da atual, a gravação é recusada (409).
    revision = Column(Integer, nullable=False, default=1)

    # Propriedade do Irriva criada/atualizada na publicação
    property_id = Column(
        Integer, ForeignKey("properties.id", ondelete="SET NULL"), nullable=True
    )
    published_at = Column(DateTime(timezone=True), nullable=True)
    published_revision = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DesignerLink(Base):
    __tablename__ = "designer_links"
    __table_args__ = (
        UniqueConstraint("project_id", "entity_key", "target_type", name="uq_designer_link"),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(
        Integer,
        ForeignKey("designer_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Id do objeto no Designer (ex.: "sec_ab12"); "property" para a propriedade
    entity_key = Column(String, nullable=False)
    # PROPERTY / ZONE / USER_PLANT / DEVICE / SENSOR
    target_type = Column(String, nullable=False)
    target_id = Column(Integer, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
