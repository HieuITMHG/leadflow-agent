from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.routers import leads
from app.schemas.response import ApiResponse
from app.services.llm import (
    LLMConfigurationError,
    LLMError,
    LLMProviderError,
    LLMRateLimitError,
    LLMResponseParseError,
)

app = FastAPI(
    title="LeadFlow API",
    version="0.1.0",
    description="Normalization, AI Fit Scoring & Lead Routing Engine",
)

app.include_router(leads.router)


@app.exception_handler(LLMConfigurationError)
async def handle_llm_config_error(
    request: Request, exc: LLMConfigurationError
) -> JSONResponse:
    correlation_id = request.headers.get("X-Correlation-Id")
    body = ApiResponse.fail(
        code="LLM_CONFIGURATION_ERROR",
        message=str(exc),
        correlation_id=correlation_id,
    )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=body.model_dump(),
    )


@app.exception_handler(LLMRateLimitError)
async def handle_llm_rate_limit_error(
    request: Request, exc: LLMRateLimitError
) -> JSONResponse:
    correlation_id = request.headers.get("X-Correlation-Id")
    body = ApiResponse.fail(
        code="LLM_RATE_LIMITED",
        message=str(exc),
        correlation_id=correlation_id,
    )
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content=body.model_dump(),
    )


@app.exception_handler(LLMResponseParseError)
async def handle_llm_parse_error(
    request: Request, exc: LLMResponseParseError
) -> JSONResponse:
    correlation_id = request.headers.get("X-Correlation-Id")
    body = ApiResponse.fail(
        code="LLM_INVALID_RESPONSE",
        message=str(exc),
        correlation_id=correlation_id,
    )
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content=body.model_dump(),
    )


@app.exception_handler(LLMProviderError)
@app.exception_handler(LLMError)
async def handle_llm_provider_error(request: Request, exc: LLMError) -> JSONResponse:
    correlation_id = request.headers.get("X-Correlation-Id")
    body = ApiResponse.fail(
        code="LLM_PROVIDER_ERROR",
        message=str(exc),
        correlation_id=correlation_id,
    )
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content=body.model_dump(),
    )


@app.get("/")
async def root():
    return {"message": "Hello FastAPI"}
