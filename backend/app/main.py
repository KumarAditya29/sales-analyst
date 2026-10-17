import os
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from app import requests_log
from app.answer import Answer, DistributorView
from app.config import GEMINI_API_KEY, GEMINI_MODEL
from app.requests_log import NotYourRequest, RequestNotFound
from app.service import AnalystService, UnknownDistributor, UnknownUser, ViewDenied

app = FastAPI(title="Sales analyst")
_service: AnalystService | None = None


class AskRequest(BaseModel):
    user_id: str
    question: str


class EscalateRequest(BaseModel):
    user_id: str


def get_service() -> AnalystService:
    """Built once. MAPPER=fake forces the keyword stub (tests, offline demos); otherwise the Gemini mapper is used."""
    global _service
    if _service is None:
        from app.mapper.known_values import load_known_values
        from app.semantic.catalog import load_catalog

        catalog, known = load_catalog(), load_known_values()
        if os.getenv("MAPPER") == "fake" or not (GEMINI_API_KEY and GEMINI_MODEL):
            from app.mapper.fake import FakeMapper

            mapper = FakeMapper()
        else:
            from app.mapper.gemini import GeminiMapper
            from app.mapper.prompt import build_system_prompt

            mapper = GeminiMapper(build_system_prompt(catalog, known))
        _service = AnalystService(mapper, catalog=catalog, known=known)
    return _service


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=Answer)
def ask(req: AskRequest, service: AnalystService = Depends(get_service)):
    try:
        return service.ask(req.user_id, req.question.strip())
    except UnknownUser:
        raise HTTPException(status_code=404, detail=f"Unknown user {req.user_id}") from None


@app.get("/distributors/{distributor_id}", response_model=DistributorView)
def distributor(distributor_id: str, user_id: str, service: AnalystService = Depends(get_service)):
    """One page per distributor: pending credit notes and amounts owed, each section shown only if the role allows it."""
    try:
        return service.distributor_view(user_id, distributor_id)
    except UnknownUser:
        raise HTTPException(status_code=404, detail=f"Unknown user {user_id}") from None
    except UnknownDistributor:
        raise HTTPException(status_code=404, detail=f"Unknown distributor {distributor_id}") from None
    except ViewDenied as e:
        raise HTTPException(status_code=403, detail=str(e)) from None


@app.get("/users")
def users(service: AnalystService = Depends(get_service)):
    """For the role switcher in the UI."""
    return [u.model_dump() for u in sorted(service.policy.users.values(), key=lambda u: (u.role, u.user_id))]


@app.get("/metrics")
def metrics(service: AnalystService = Depends(get_service)):
    return [{"id": m.id, "name": m.name, "owner": m.owner, "official": m.official, "deprecated": m.deprecated, "definition": m.definition,
             "dims": m.dims, "synonyms": m.synonyms} for m in service.catalog.metrics.values()]


@app.get("/requests")
def requests(
    reason: Literal["undefined_metric", "ambiguous", "denied", "period_unavailable", "mapper_error"] | None = None,
    status: Literal["open"] | None = None,
    escalated: bool | None = None,
    service: AnalystService = Depends(get_service),
):
    """The data-team request log, newest last. Filter with ?reason=undefined_metric (or denied, period_unavailable, ...) or ?escalated=true."""
    return requests_log.list_requests(service.requests_path, reason=reason, status=status, escalated=escalated)


@app.post("/requests/{request_id}/escalate")
def escalate_request(request_id: str, req: EscalateRequest, service: AnalystService = Depends(get_service)):
    """"Tell the data team this matters": flags the request already logged for this user's question. Only its owner can."""
    if service.policy.user(req.user_id) is None:
        raise HTTPException(status_code=404, detail=f"Unknown user {req.user_id}")
    try:
        return requests_log.escalate(request_id, req.user_id, service.requests_path)
    except RequestNotFound:
        raise HTTPException(status_code=404, detail=f"Unknown request {request_id}") from None
    except NotYourRequest:
        raise HTTPException(status_code=403, detail="Only the person who asked can escalate a request.") from None
