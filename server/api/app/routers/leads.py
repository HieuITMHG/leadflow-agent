from fastapi import APIRouter, Depends, Header

from app.schemas.response import ApiResponse
from app.schemas.scoring import ScoringLeadRequest, ScoringLeadResponse
from app.schemas.unified_lead import UnifiedLead
from app.schemas.webform import WebFormInput
from app.services.llm import BaseLLMClient, get_llm_client
from app.services.normalizer import normalize_webform
from app.services.scorer import score_lead
from app.settings import verify_internal_token

router = APIRouter(
    prefix="/v1/leads",
    tags=["Leads"],
    dependencies=[Depends(verify_internal_token)],
)


@router.post("/normalize/webform", response_model=ApiResponse[UnifiedLead])
async def normalize_webform_endpoint(
    payload: WebFormInput,
    x_correlation_id: str | None = Header(default=None, alias="X-Correlation-Id"),
) -> ApiResponse[UnifiedLead]:
    unified = normalize_webform(payload, correlation_id=x_correlation_id)
    return ApiResponse.ok(
        data=unified,
        message="Webform lead normalized successfully",
        correlation_id=unified.meta.correlation_id,
    )


@router.post("/score", response_model=ApiResponse[ScoringLeadResponse])
async def score_lead_endpoint(
    payload: ScoringLeadRequest,
    x_correlation_id: str | None = Header(default=None, alias="X-Correlation-Id"),
    llm_client: BaseLLMClient = Depends(get_llm_client),
) -> ApiResponse[ScoringLeadResponse]:
    correlation_id = x_correlation_id or payload.meta.correlation_id
    if correlation_id and not payload.meta.correlation_id:
        payload.meta.correlation_id = correlation_id

    scored = await score_lead(payload, llm_client=llm_client)
    return ApiResponse.ok(
        data=scored,
        message="Lead scored successfully",
        correlation_id=correlation_id,
    )
