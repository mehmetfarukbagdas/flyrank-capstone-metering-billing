from typing import Optional
from pydantic import BaseModel, Field


class TenantCreate(BaseModel):
    name: str
    plan_id: str = "free"


class TenantOut(BaseModel):
    id: str
    name: str
    plan_id: str
    subscription_status: str

    class Config:
        from_attributes = True


class TokenBreakdown(BaseModel):
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0


class GenerateRequest(BaseModel):
    tenant_id: str
    type: str = Field(..., description="'api_call' or 'ai_tokens'")
    quantity: Optional[int] = Field(
        default=None, description="Required for type='api_call' (usually 1)"
    )
    tokens: Optional[TokenBreakdown] = Field(
        default=None, description="Required for type='ai_tokens'"
    )


class CheckoutRequest(BaseModel):
    tenant_id: str
