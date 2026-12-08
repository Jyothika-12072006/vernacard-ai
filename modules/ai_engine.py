"""
AI engine: one small interface in front of the LLM provider.

Every other module only calls `generate_json(provider, prompt)`. To add a new
provider (for example OpenAI or a local model) you write one new class with a
`generate(prompt) -> str` method and add it to `get_provider()`. Nothing else
in the app needs to change.
"""
import json
import re

from utils.config import get_setting

SETUP_INSTRUCTIONS = (
    "No Gemini API key was found.\n\n"
    "1. Create a free key at https://aistudio.google.com/apikey\n"
    "2. Local: copy `.env.example` to `.env` and set `GEMINI_API_KEY=your_key`\n"
    "3. Streamlit Cloud: App settings -> Secrets -> add `GEMINI_API_KEY = \"your_key\"`\n"
    "4. Restart the app."
)


class AIEngineError(Exception):
    """Any problem talking to the LLM or understanding its reply."""


class MissingAPIKeyError(AIEngineError):
    """The provider needs an API key that has not been configured."""


class LLMProvider:
    """Base class: every provider turns a prompt into a text reply."""
    name = "base"

    def generate(self, prompt: str) -> str:
        raise NotImplementedError


class GeminiProvider(LLMProvider):
    """Google Gemini through the official Google Gen AI SDK (`google-genai`)."""
    name = "gemini"

    def __init__(self, api_key: str, model: str):
        if not api_key:
            raise MissingAPIKeyError(SETUP_INSTRUCTIONS)
        from google import genai  # imported here so tests don't need network
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def generate(self, prompt: str) -> str:
        from google.genai import types
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,                        # low = factual, repeatable
                    response_mime_type="application/json",  # ask for pure JSON
                ),
            )
        except Exception as exc:  # network errors, invalid key, quota, etc.
            raise AIEngineError(f"Gemini API request failed: {exc}") from exc
        text = response.text
        if not text:
            raise AIEngineError("Gemini returned an empty response (it may have been blocked).")
        return text


def get_provider() -> LLMProvider:
    """Build the provider chosen in settings (default: Gemini)."""
    name = get_setting("LLM_PROVIDER", "gemini").lower()
    if name == "gemini":
        return GeminiProvider(
            api_key=get_setting("GEMINI_API_KEY"),
            model=get_setting("GEMINI_MODEL", "gemini-2.5-flash"),
        )
    raise AIEngineError(f"Unknown LLM_PROVIDER '{name}'. Supported: gemini")


def parse_json(text: str) -> dict:
    """
    Turn the model's reply into a dict, tolerating common mistakes:
    markdown code fences and extra text around the JSON object.
    """
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise AIEngineError("The AI reply did not contain JSON.")
        try:
            result = json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError as exc:
            raise AIEngineError(f"The AI reply was malformed JSON: {exc}") from exc
    if not isinstance(result, dict):
        raise AIEngineError("Expected a JSON object from the AI.")
    return result


def generate_json(provider: LLMProvider, prompt: str, retries: int = 1) -> dict:
    """Call the LLM and parse JSON. On malformed JSON, retry once with a reminder."""
    last_error = None
    for attempt in range(retries + 1):
        reminder = "" if attempt == 0 else \
            "\n\nIMPORTANT: Your previous reply was not valid JSON. Reply with ONE valid JSON object only."
        try:
            return parse_json(provider.generate(prompt + reminder))
        except MissingAPIKeyError:
            raise
        except AIEngineError as exc:
            last_error = exc
            if "request failed" in str(exc):  # API errors: don't burn quota retrying
                break
    raise last_error
