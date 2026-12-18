"""Client "mock": trả lời mô phỏng, không cần mạng — dùng cho test và demo offline."""

from __future__ import annotations

import re

from xiaozhi.llm.base import (
    BaseLLMClient,
    ChatReply,
    LLMError,
    Message,
    ToolCall,
    ToolSpec,
)

_URL_RE = re.compile(r"(https?://\S+|www\.\S+|[a-z0-9-]+\.(com|vn|net|org)\S*)", re.I)

_GREETINGS = (
    "Xin chào! Mình là Xiaozhi (chế độ mô phỏng — chưa có API key nên "
    "không gọi AI thật). Bạn có thể thử: 'mở google.com', "
    "'nhắc việc 10 phút nữa họp', 'mấy giờ rồi'."
)


class MockLLMClient(BaseLLMClient):
    """Mô phỏng hành vi LLM có công cụ, chạy hoàn toàn offline.

    - Lượt cuối cùng là tool result -> trả lời cảm ơn kèm nội dung tool.
    - Lượt đầu thấy "mở <tên>" -> trả về tool_call open_url/open_app.
    - Còn lại -> câu trả lời mẫu có sẵn (scripted nếu truyền `replies`).
    """

    name = "mock"

    def __init__(self, replies: list[str] | None = None, fail: LLMError | None = None):
        self._replies = list(replies or [])
        self.fail = fail  # mô phỏng lỗi để test router
        self.calls: list[list[Message]] = []

    def chat(self, messages: list[Message], tools: list[ToolSpec] | None = None) -> ChatReply:
        self.calls.append(messages)
        if self.fail:
            raise self.fail

        last = messages[-1] if messages else {}
        if last.get("role") == "tool":
            return ChatReply(text=f"Đã thực hiện xong. Kết quả: {last.get('content')}")

        user_text = str(last.get("content", ""))
        lowered = user_text.lower()

        if "mở" in lowered or "open" in lowered:
            match = _URL_RE.search(user_text)
            if match:
                url = match.group(1)
                if not url.startswith("http"):
                    url = "https://" + url
                return ChatReply(
                    tool_calls=[ToolCall(id="call_1", name="open_url", arguments={"url": url})]
                )
            if any(w in lowered for w in ("youtube", "chrome", "notepad", "word")):
                app = next(
                    w for w in ("youtube", "chrome", "notepad", "word") if w in lowered
                )
                return ChatReply(
                    tool_calls=[ToolCall(id="call_1", name="open_app", arguments={"name": app})]
                )

        if "nhắc" in lowered and any(ch.isdigit() for ch in user_text):
            digits = [int(d) for d in re.findall(r"\d+", user_text)]
            return ChatReply(
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="add_reminder",
                        arguments={"text": user_text, "due_in_minutes": digits[0] if digits else 10},
                    )
                ]
            )

        if self._replies:
            return ChatReply(text=self._replies.pop(0))
        return ChatReply(text=_GREETINGS)

    def ping(self) -> tuple[bool, str]:
        return True, "OK (mock — không cần mạng)"
