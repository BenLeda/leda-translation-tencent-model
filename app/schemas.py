from __future__ import annotations

from typing import Literal

from pydantic import AliasChoices, BaseModel, Field, field_validator, model_validator


LanguageCode = Literal["zh-CN", "en", "es", "de"]
SourceLanguageCode = Literal["auto", "zh-CN", "en", "es", "de"]
CommunicationLanguageCode = Literal["auto", "en", "es", "de"]
SceneCode = Literal["sales", "maintenance", "expansion"]
ToneCode = Literal["direct", "neutral-business", "apologetic"]
ReportedToneCode = Literal["plain", "direct", "neutral-business", "apologetic"]
MediaTypeCode = Literal["image", "video", "audio", "document"]

MAX_CONTEXT_MESSAGES = 200
MAX_CONTEXT_CHARS = 30_000
MAX_CONTEXT_MESSAGE_CHARS = 10_000
MAX_ASSISTANT_HISTORY_MESSAGES = 8
MAX_ASSISTANT_HISTORY_CHARS = 12_000
MAX_ASSISTANT_TURN_CHARS = 2_000


class TranslateRequest(BaseModel):
    # 长度上限由 settings.max_text_length 在路由层判断，超限返回 413；
    # 这里只拦空串，避免配置改了却被写死的参数校验提前拒绝。
    text: str = Field(min_length=1)
    source_language: SourceLanguageCode = "auto"
    target_language: LanguageCode
    # 语气对齐已停用：接口不再接收 scene / tone，代码保留在下方类型与
    # compare_service.infer_tone、hunyuan_provider._TONE_RULES 里，别再接回请求。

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


class ConversationMessage(BaseModel):
    sender: Literal["customer", "sales"]
    text: str = Field(min_length=1, max_length=MAX_CONTEXT_MESSAGE_CHARS)
    sent_at: str | None = Field(default=None, max_length=80)
    media_type: MediaTypeCode | None = None

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("context message must not be blank")
        return value


def _validate_context_budget(messages: list[ConversationMessage]) -> None:
    total_chars = sum(len(message.text) for message in messages)
    if total_chars > MAX_CONTEXT_CHARS:
        raise ValueError(
            f"conversation_context exceeds {MAX_CONTEXT_CHARS} characters"
        )


class AssistantTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_ASSISTANT_TURN_CHARS)

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("assistant history content must not be blank")
        return value


class CommunicateRequest(BaseModel):
    message: str = Field(
        min_length=1,
        max_length=4000,
        validation_alias=AliasChoices("message", "sales_input"),
    )
    target_language: CommunicationLanguageCode = "auto"
    conversation_context: list[ConversationMessage] = Field(
        default_factory=list, max_length=MAX_CONTEXT_MESSAGES
    )
    context_note: str = Field(default="", max_length=300)
    history: list[AssistantTurn] = Field(
        default_factory=list, max_length=MAX_ASSISTANT_HISTORY_MESSAGES
    )
    previous_canonical_zh: str = Field(default="", max_length=4000)
    previous_translation: str = Field(default="", max_length=8000)

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message must not be blank")
        return value

    @model_validator(mode="after")
    def context_within_budget(self):
        _validate_context_budget(self.conversation_context)
        if sum(len(turn.content) for turn in self.history) > MAX_ASSISTANT_HISTORY_CHARS:
            raise ValueError(
                f"communication history exceeds {MAX_ASSISTANT_HISTORY_CHARS} characters"
            )
        return self


class CommunicateResponse(BaseModel):
    status: Literal["ready", "need_sales_input", "answer"]
    questions: list[str] = Field(default_factory=list)
    canonical_zh: str = ""
    translation: str = ""
    answer: str = ""
    target_language: CommunicationLanguageCode
    glossary_terms: list[GlossaryTerm] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    needs_human: bool = False
    review: dict | None = None


class AssistantRequest(BaseModel):
    """A question to the internal AI assistant, separate from translation."""

    message: str = Field(min_length=1, max_length=4000)
    conversation_context: list[ConversationMessage] = Field(
        default_factory=list, max_length=MAX_CONTEXT_MESSAGES
    )
    history: list[AssistantTurn] = Field(
        default_factory=list, max_length=MAX_ASSISTANT_HISTORY_MESSAGES
    )
    context_note: str = Field(default="", max_length=300)

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("assistant message must not be blank")
        return value

    @model_validator(mode="after")
    def context_within_budget(self):
        _validate_context_budget(self.conversation_context)
        if sum(len(turn.content) for turn in self.history) > MAX_ASSISTANT_HISTORY_CHARS:
            raise ValueError(
                f"assistant history exceeds {MAX_ASSISTANT_HISTORY_CHARS} characters"
            )
        return self


class AssistantResponse(BaseModel):
    reply: str = Field(min_length=1, max_length=12_000)


class WhatsAppContextResponse(BaseModel):
    source: Literal["provider", "store"]
    provider: str = ""
    session: str
    chat_id: str
    messages: list[ConversationMessage] = Field(default_factory=list)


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
    communication_provider_ready: bool = False
    communication_ready: bool = False
    assistant_provider_ready: bool = False
    assistant_ready: bool = False
    whatsapp_context_ready: bool = False
    whatsapp_history_provider: str = ""


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str | None = None


class FeedbackDiagnostic(BaseModel):
    """只在运营提交差评时保存，便于定位沟通翻译问题。"""

    sales_input: str = Field(default="", max_length=4000)
    tip: str = Field(default="", max_length=4000)
    canonical_zh: str = Field(default="", max_length=4000)
    previous_canonical_zh: str = Field(default="", max_length=4000)
    previous_translation: str = Field(default="", max_length=8000)
    conversation_context: list[ConversationMessage] = Field(
        default_factory=list, max_length=MAX_CONTEXT_MESSAGES
    )

    @model_validator(mode="after")
    def context_within_budget(self):
        _validate_context_budget(self.conversation_context)
        return self


class FeedbackRequest(BaseModel):
    """运营对某一条翻译的反馈（扩展里的 👍/👎 + 原因标签）。"""

    request_id: str = Field(min_length=8, max_length=80)
    verdict: Literal["good", "bad"]
    reasons: list[str] = Field(default_factory=list)
    comment: str = Field(default="", max_length=2000)
    corrected_text: str = Field(default="", max_length=10000)
    diagnostic: FeedbackDiagnostic | None = None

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

