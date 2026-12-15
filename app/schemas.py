from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


LanguageCode = Literal["zh-CN", "en", "es", "de"]
SourceLanguageCode = Literal["auto", "zh-CN", "en", "es", "de"]
SceneCode = Literal["sales", "maintenance", "expansion"]
ToneCode = Literal["direct", "neutral-business", "apologetic"]
ReportedToneCode = Literal["plain", "direct", "neutral-business", "apologetic"]


class TranslateRequest(BaseModel):
    # 长度上限由 settings.max_text_length 在路由层判断，超限返回 413；
    # 这里只拦空串，避免配置改了却被写死的参数校验提前拒绝。
    text: str = Field(min_length=1)
    source_language: SourceLanguageCode = "auto"
    target_language: LanguageCode
    # Both are optional hints from the caller. scene only picks a default tone;
    # an explicit tone always wins.
    scene: SceneCode | None = None
    tone: ToneCode | None = None

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("text must not be blank")
        return value


class GlossaryTerm(BaseModel):
    source: str
    translation: str


class CompareRequest(BaseModel):
    """对照页用的请求：源语言可以留空表示自动识别，目标语言必填。"""

    text: str = Field(min_length=1, max_length=1500)
    source_language: str = "auto"
    target_language: str
    tone: ToneCode | None = None

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("text must not be blank")
        return value


class TranslateResponse(BaseModel):
    translation: str
    detected_language: str
    language_confidence: float = Field(ge=0.0, le=1.0)
    target_language: LanguageCode
    glossary_terms: list[GlossaryTerm] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    tone: ReportedToneCode = "plain"
    polish_applied: bool = False
    needs_human: bool = False
    review: dict | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    glossary_entries: int
    glossary_ready: bool
    translation_provider: str
    general_translation_ready: bool
    translation_ready: bool
    polish_enabled: bool = False
    polish_ready: bool = False
    review_enabled: bool = True


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str | None = None


class FeedbackRequest(BaseModel):
    """运营对某一条翻译的反馈（扩展里的 👍/👎 + 原因标签）。"""

    request_id: str = Field(min_length=8, max_length=80)
    verdict: Literal["good", "bad"]
    reasons: list[str] = Field(default_factory=list)
    comment: str = Field(default="", max_length=2000)
    corrected_text: str = Field(default="", max_length=10000)

    @field_validator("reasons")
    @classmethod
    def _clean_reasons(cls, value: list[str]) -> list[str]:
        allowed = {"term", "tone", "meaning", "omission", "grammar", "other"}
        cleaned: list[str] = []
        for item in value or []:
            code = str(item).strip().lower()
            if code in allowed and code not in cleaned:
                cleaned.append(code)
        return cleaned


class SentRequest(BaseModel):
    """扩展从聊天窗口抓到的实际发送文本。"""

    request_id: str = Field(min_length=8, max_length=80)
    sent_text: str = Field(default="", max_length=20000)
    edited: bool | None = None

