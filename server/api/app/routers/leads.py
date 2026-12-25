from fastapi import APIRouter, Depends, Header

from app.schemas.response import ApiResponse
from app.schemas.unified_lead import UnifiedLead
from app.schemas.webform import WebFormInput
from app.schemas.scoring import ScoringLeadResponse, ScoringLeadRequest
from app.services.normalizer import normalize_webform
from app.settings import verify_internal_token

router = APIRouter(
    prefix="/v1/leads",
    tags=["Normalize"],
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

@router.post("/score")
async def score_lead(payload: ScoringLeadRequest,
                     x_correlation_id: str | None = Header(default=None, alias="X-Correlation-Id")
                     ):
    print(payload)
    print(x_correlation_id)
    return ApiResponse.ok(
        data = {"name": "hehe"},
        message="vcl lun"
    )
