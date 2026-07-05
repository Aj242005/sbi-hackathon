import json
import logging
import uuid
import inspect
from typing import get_type_hints
import httpx
from google import genai
from app.config import get_settings

logger = logging.getLogger("sanjog.services.llm_client")
settings = get_settings()

MODEL_MAPPING = {
    "gemini-2.5-flash": "google/gemini-2.5-flash"
}

def function_to_openai_tool(func):
    # Extract underlying function if wrapped in a LangChain tool
    if hasattr(func, "func") and func.func:
        func = func.func
    elif hasattr(func, "coroutine") and func.coroutine:
        func = func.coroutine

    sig = inspect.signature(func)
    doc = inspect.getdoc(func) or ""
    
    properties = {}
    required = []
    
    type_hints = get_type_hints(func)
    
    for param_name, param in sig.parameters.items():
        if param_name in ("self", "cls"):
            continue
            
        param_type = type_hints.get(param_name, str)
        if param_type == int:
            schema_type = "integer"
        elif param_type == float:
            schema_type = "number"
        elif param_type == bool:
            schema_type = "boolean"
        else:
            schema_type = "string"
            
        properties[param_name] = {
            "type": schema_type
        }
        
        if param.default == inspect.Parameter.empty:
            required.append(param_name)
            
    return {
        "type": "function",
        "function": {
            "name": func.__name__,
            "description": doc,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required
            }
        }
    }

class OpenRouterFunctionCall:
    def __init__(self, name: str, args: dict):
        self.name = name
        self.args = args

class OpenRouterPart:
    def __init__(self, text: str = None, function_call: OpenRouterFunctionCall = None):
        self.text = text
        self.function_call = function_call

class OpenRouterContent:
    def __init__(self, role: str, parts: list[OpenRouterPart]):
        self.role = role
        self.parts = parts

class OpenRouterCandidate:
    def __init__(self, content: OpenRouterContent):
        self.content = content

class OpenRouterResponse:
    def __init__(self, text: str, function_calls: list[OpenRouterFunctionCall] = None, candidates: list[OpenRouterCandidate] = None):
        self.text = text
        self.function_calls = function_calls or []
        self.candidates = candidates or []

class MessageConverter:
    def __init__(self):
        self.call_ids = {}

    def gemini_to_openai(self, contents):
        openai_messages = []
        
        # If contents is a single string
        if isinstance(contents, str):
            return [{"role": "user", "content": contents}]
            
        for msg in contents:
            if isinstance(msg, str):
                openai_messages.append({"role": "user", "content": msg})
                continue
            
            if isinstance(msg, dict):
                role = msg.get("role")
                parts = msg.get("parts", [])
            else:
                role = getattr(msg, "role", "model")
                parts = getattr(msg, "parts", [])
                
            if role == "model":
                role = "assistant"
            elif role != "user" and role != "system" and role != "assistant":
                role = "user"
            
            text_content = ""
            tool_calls = []
            
            if isinstance(parts, str):
                text_content = parts
                parts = []
            elif not isinstance(parts, list):
                parts = [parts]

            for part in parts:
                if isinstance(part, str):
                    text_content += part
                elif isinstance(part, dict):
                    if "text" in part:
                        text_content += part["text"]
                    elif "function_call" in part:
                        fc = part["function_call"]
                        name = fc.get("name")
                        args = fc.get("args", {})
                        call_id = f"call_{uuid.uuid4().hex[:8]}"
                        if name not in self.call_ids:
                            self.call_ids[name] = []
                        self.call_ids[name].append(call_id)
                        
                        tool_calls.append({
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": name,
                                "arguments": json.dumps(args)
                            }
                        })
                    elif "function_response" in part:
                        fr = part["function_response"]
                        name = fr.get("name")
                        response_val = fr.get("response", {})
                        
                        call_id = None
                        if name in self.call_ids and self.call_ids[name]:
                            call_id = self.call_ids[name].pop(0)
                        if not call_id:
                            call_id = f"call_{uuid.uuid4().hex[:8]}"
                        
                        openai_messages.append({
                            "role": "tool",
                            "tool_call_id": call_id,
                            "name": name,
                            "content": json.dumps(response_val)
                        })
                else:
                    p_text = getattr(part, "text", None)
                    p_fc = getattr(part, "function_call", None)
                    if p_text:
                        text_content += p_text
                    elif p_fc:
                        name = p_fc.name
                        args = p_fc.args
                        if not isinstance(args, dict):
                            args = dict(args) if args else {}
                        call_id = f"call_{uuid.uuid4().hex[:8]}"
                        if name not in self.call_ids:
                            self.call_ids[name] = []
                        self.call_ids[name].append(call_id)
                        
                        tool_calls.append({
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": name,
                                "arguments": json.dumps(args)
                            }
                        })
            
            if role != "tool":
                msg_obj = {"role": role}
                has_something = False
                if text_content:
                    msg_obj["content"] = text_content
                    has_something = True
                if tool_calls:
                    msg_obj["tool_calls"] = tool_calls
                    has_something = True
                if has_something:
                    openai_messages.append(msg_obj)
                    
        return openai_messages

class OpenRouterModels:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.converter = MessageConverter()

    def generate_content(self, model: str, contents, config: dict = None) -> OpenRouterResponse:
        logger.info(f"OpenRouter generate_content called with model: {model}")
        
        # 1. Map model
        mapped_model = MODEL_MAPPING.get(model, model)
        
        # 2. Convert contents/messages
        messages = self.converter.gemini_to_openai(contents)
        
        # 3. Build payload
        payload = {
            "model": mapped_model,
            "messages": messages,
        }
        
        if config:
            if "temperature" in config:
                payload["temperature"] = config["temperature"]
            if "max_output_tokens" in config:
                payload["max_tokens"] = config["max_output_tokens"]
            if "tools" in config and config["tools"]:
                # Convert tools list
                openai_tools = [function_to_openai_tool(t) for t in config["tools"]]
                payload["tools"] = openai_tools
                
        # 4. Make request using httpx
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/google/sanjog",
            "X-Title": "Project SANJOG",
        }
        
        try:
            with httpx.Client(timeout=60.0) as client:
                logger.debug(f"Sending payload to OpenRouter: {json.dumps(payload)}")
                res = client.post(url, headers=headers, json=payload)
                res.raise_for_status()
                response_json = res.json()
                
            if "error" in response_json:
                raise Exception(f"OpenRouter Error response: {response_json['error']}")
                
            choice = response_json["choices"][0]
            msg = choice["message"]
            text = msg.get("content") or ""
            
            # Parse tool calls if any
            tool_calls = msg.get("tool_calls", [])
            function_calls = []
            parts = []
            
            if text:
                parts.append(OpenRouterPart(text=text))
                
            for tc in tool_calls:
                if tc.get("type") == "function":
                    fn = tc["function"]
                    name = fn["name"]
                    args_str = fn.get("arguments", "{}")
                    try:
                        args = json.loads(args_str)
                    except Exception:
                        args = {}
                    fc = OpenRouterFunctionCall(name=name, args=args)
                    function_calls.append(fc)
                    parts.append(OpenRouterPart(function_call=fc))
                    
            content_obj = OpenRouterContent(role="model", parts=parts)
            candidate_obj = OpenRouterCandidate(content=content_obj)
            
            return OpenRouterResponse(
                text=text,
                function_calls=function_calls,
                candidates=[candidate_obj]
            )
            
        except Exception as e:
            logger.error(f"OpenRouter generate_content failed: {e}")
            raise

class OpenRouterClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.models = OpenRouterModels(api_key)

def get_llm_client() -> genai.Client | OpenRouterClient:
    """
    Returns an OpenRouterClient if OPENROUTER_API_KEY is configured in settings,
    otherwise falls back to Google's genai.Client.
    """
    if settings.openrouter_api_key:
        logger.info("Initializing OpenRouter Client (OPENROUTER_API_KEY is set).")
        return OpenRouterClient(settings.openrouter_api_key)
    else:
        logger.info("Initializing standard Google GenAI Client.")
        return genai.Client(api_key=settings.google_api_key)
