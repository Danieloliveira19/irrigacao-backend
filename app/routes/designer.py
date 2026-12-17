"""
Rotas do Irriva Designer 3D (módulo IrrivaDesigner3D).

/designer/projects            projetos 3D salvos no servidor
/designer/projects/{id}/publish/preview   o que a publicação vai criar/atualizar
/designer/projects/{id}/publish           publica (confirm=true); nada é ligado
/designer/projects/{id}/published         situação do que foi publicado
/designer/projects/{id}/automation        liga/desliga a automação por setor

Todas exigem login e só enxergam os projetos do usuário logado.
"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.deps import get_db
from app.models.user import User
from app.schemas.designer import (
    AutomationIn,
    DesignerProjectIn,
    DesignerProjectOut,
    DesignerProjectSummary,
    DesignerProjectUpdate,
    PublishedState,
    PublishIn,
    PublishPlan,
    PublishResult,
)
from app.services.designer_service import DesignerService

router = APIRouter(prefix="/designer", tags=["Designer 3D"])


def designer(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DesignerService:
    return DesignerService(db, current_user.id)


@router.get("/projects", response_model=list[DesignerProjectSummary])
def list_projects(svc: DesignerService = Depends(designer)):
    return svc.list_projects()


@router.post("/projects", response_model=DesignerProjectOut, status_code=201)
def create_project(payload: DesignerProjectIn, svc: DesignerService = Depends(designer)):
    return svc.create_project(payload)


@router.get("/projects/{project_id}", response_model=DesignerProjectOut)
def get_project(project_id: int, svc: DesignerService = Depends(designer)):
    return svc.get_project(project_id)


@router.put("/projects/{project_id}", response_model=DesignerProjectOut)
def update_project(
    project_id: int, payload: DesignerProjectUpdate, svc: DesignerService = Depends(designer)
):
    """Grava uma nova revisão. 409 se a revisão enviada não for a atual."""
    return svc.update_project(project_id, payload)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: int, svc: DesignerService = Depends(designer)):
    """Apaga o projeto 3D. Propriedade, setores e equipamentos publicados continuam."""
    svc.delete_project(project_id)
    return Response(status_code=204)


@router.post("/projects/{project_id}/publish/preview", response_model=PublishPlan)
def preview_publish(project_id: int, payload: PublishIn, svc: DesignerService = Depends(designer)):
    return svc.preview(project_id, payload)


@router.post("/projects/{project_id}/publish", response_model=PublishResult)
def publish(project_id: int, payload: PublishIn, svc: DesignerService = Depends(designer)):
    """
    Cria/atualiza propriedade, setores, plantas, dispositivos e sensores.
    Não liga nada: setores, regras e sensores novos entram desativados.
    """
    return svc.publish(project_id, payload)


@router.get("/projects/{project_id}/published", response_model=PublishedState)
def published_state(project_id: int, svc: DesignerService = Depends(designer)):
    return svc.state(project_id)


@router.post("/projects/{project_id}/automation", response_model=PublishedState)
def set_automation(project_id: int, payload: AutomationIn, svc: DesignerService = Depends(designer)):
    """
    Liga (enabled=true, confirm=true) ou desliga a automação dos setores.
    Para ligar, o setor precisa de cultura, sensor de umidade e válvula
    (ou bomba) com número de série associado.
    """
    return svc.set_automation(project_id, payload)
