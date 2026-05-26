import json
import time
import httpx
from openai import AsyncOpenAI
from openai.types.responses import (
    ResponseTextDeltaEvent,
    ResponseReasoningSummaryTextDeltaEvent,
    ResponseOutputItemAddedEvent,
    ResponseFunctionToolCall,
    )
from agents import(
    ToolCallItem,
    ToolCallOutputItem,
    OpenAIChatCompletionsModel,
    ModelSettings,
    # OpenAIResponsesModel # Maybe for future v1/responses support
    )

from agents import Agent, Runner, function_tool, set_tracing_disabled
set_tracing_disabled(True)


# --- TOOLS HERE ---

# @function_tool
# def return_hello() -> str:
#     return "Hello!"

TOOLS=[] # [return_hello]

# --- TOOLS HERE ---


def filter_system(messages):
    user_start_trigger = None
    final_messages = []
    instructions = ""
    for message in messages:
        role = message.get("role")
        content = message.get('content', '')
        if role == "system" and not user_start_trigger:
            instructions += content + '\n\n'
            instructions.strip()
        else:
            user_start_trigger = True
        if role in {"user", "system"}:
            final_messages.append({"role": "user", "content": content})
        if role == "assistant":
            if content:
                final_messages.append({"role": "assistant", "content": content})
    return instructions, final_messages

# Creates a reasoning/content chunk for streaming
def chunk_to_request(chunk_id: str, chunk_content: str, chunk_type: str, model: str):
    if chunk_type not in {'content', 'reasoning'}: 
        raise Exception("Type must be either `reasoning` or `content`")
        
    converted_chunk = {
        "id": chunk_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model,
        "choices": [{
            "index": 0,
            "delta": {},
            "finish_reason": None
        }]
    }
    
    if chunk_type == 'reasoning':
        converted_chunk['choices'][0]['delta'] = {"reasoning_content": chunk_content}
    if chunk_type == 'content':
        converted_chunk['choices'][0]['delta'] = {"content": chunk_content}
        
    return f"data: {json.dumps(converted_chunk)}\n\n"


async def strip_phantom_assistant_msg(request: httpx.Request):
    if request.method == "POST" and b"messages" in request.content:
        try:
            body = json.loads(request.content.decode("utf-8"))
            messages = body.get("messages", [])
            
            cleaned_messages = []
            for msg in messages:
                if msg.get("role") == "assistant" and msg.get("content") in ["", None] and not msg.get("tool_calls"):
                    continue # Remove phantom message
                cleaned_messages.append(msg)
            
            body["messages"] = cleaned_messages
            
            # Re-encode the payload and update the request stream/headers
            new_content = json.dumps(body).encode("utf-8")
            request.stream = httpx.ByteStream(new_content)
            request.headers["Content-Length"] = str(len(new_content))
            
        except Exception as e:
            print(f"Interceptor Error: {e}")

# Reasoning parser for providers that only support <tags>...</tags> (use thinking_tags param)
class TagStreamParser:
    """A clean state machine to parse custom XML tags out of a text stream."""
    def __init__(self, start_tag: str, end_tag: str):
        self.start_tag = start_tag
        self.end_tag = end_tag
        self.buffer = ""
        self.is_thinking = False

    def process(self, chunk: str):
        self.buffer += chunk
        results = [] 
        
        while True:
            target_tag = self.end_tag if self.is_thinking else self.start_tag
            current_type = 'reasoning' if self.is_thinking else 'content'
            
            if target_tag in self.buffer:
                part, self.buffer = self.buffer.split(target_tag, 1)
                if part:
                    results.append((part, current_type))
                self.is_thinking = not self.is_thinking
            else:
                hold_len = len(target_tag) - 1
                if hold_len > 0 and len(self.buffer) > hold_len:
                    safe_part = self.buffer[:-hold_len]
                    self.buffer = self.buffer[-hold_len:]
                    if safe_part:
                        results.append((safe_part, current_type))
                elif hold_len == 0:
                    results.append((self.buffer, current_type))
                    self.buffer = ""
                break
                
        return results

    def flush(self):
        if self.buffer:
            return [(self.buffer, 'reasoning' if self.is_thinking else 'content')]
        return []

# Initilaize agent for requests
class AgentRequest:
    def __init__(self, base_url, api_key, body):
        self.extracted_body = body
        custom_httpx_client = httpx.AsyncClient(
            event_hooks={'request': [strip_phantom_assistant_msg]}
        )
        # Initialize client
        self.custom_client = AsyncOpenAI(base_url=base_url, api_key=api_key, http_client=custom_httpx_client)
        self.extracted_model = self.extracted_body.pop('model')
        
        self.model = OpenAIChatCompletionsModel(
            model=self.extracted_model, 
            openai_client=self.custom_client
        )
        
        # Initialize settings
        self.messages = self.extracted_body.pop('messages', '')
        self.thinking_tags = self.extracted_body.pop('thinking_tags', None)
        
        self.model_settings = ModelSettings(
            temperature=self.extracted_body.pop('temperature', 1.0),
            top_p=self.extracted_body.pop('top_p', 1.0),
            max_tokens=self.extracted_body.pop('max_tokens', 8192),
            extra_body=self.extracted_body
        )
        # Convert messages
        self.instructions, self.input = filter_system(self.messages)
    
        self.agent = Agent(
            name="_", # Not important imo
            model=self.model,
            instructions=self.instructions,
            tools=TOOLS,
            model_settings=self.model_settings
        )
        

async def generate_static_response(base_url, api_key, body):
    extracted_body = body

    agent_request = AgentRequest(base_url, api_key, extracted_body)
    
    response = await Runner.run(agent_request.agent, input=agent_request.input)
    
    # Get the final text from the agent
    final_reasoning = ""
    last_called_tool = None
    for block in response.raw_responses:
        if getattr(block.output[0], 'type', False) == 'reasoning':
            final_reasoning += block.output[0].summary[0].text + '\n\n'
        if isinstance(block, ResponseFunctionToolCall):
            last_called_tool = block.name
            final_reasoning += f"[TOOL CALL DETECTED: {last_called_tool}] [ARGS: {block.arguments}]\n\n"
    if not final_reasoning: final_reasoning = None
    final_text = response.final_output
    
    # Format according to OpenAI standard spec for static completions
    static_response = {
        "id": f"chatcmpl-proxy-{int(time.time())}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": agent_request.extracted_model,
        "choices": [{
            "index": 0,
            "message": {
                "role": "assistant",
                "content": final_text,
                "reasoning_content": final_reasoning
            },
            "finish_reason": "stop"
        }]
    }
    
    return static_response
    
    
async def generate_streaming_response(base_url, api_key, body):
    CHUNK_ID = f"chatcmpl-proxy-{int(time.time())}"
    
    extracted_body = body
    agent_request = AgentRequest(base_url, api_key, extracted_body)
    extracted_model = agent_request.extracted_model

    tags = agent_request.thinking_tags
    stream_parser = None
    if isinstance(tags, list) and len(tags) == 2:
        stream_parser = TagStreamParser(start_tag=tags[0], end_tag=tags[1])
    
    try:
        response = Runner.run_streamed(agent_request.agent, input=agent_request.input)
        tool_names_by_id = {}

        async for event in response.stream_events():
            # --- RAW LLM EVENTS ---
            if event.type == "raw_response_event":
                
                # 1. Native API Reasoning
                if isinstance(event.data, ResponseReasoningSummaryTextDeltaEvent):
                    yield chunk_to_request(CHUNK_ID, event.data.delta, 'reasoning', extracted_model)
                
                # 2. Tool Calls (API-level)
                if isinstance(event.data, ResponseOutputItemAddedEvent):
                    if isinstance(event.data.item, ResponseFunctionToolCall):
                        tool_msg = f'\n\n`[TOOL CALL DETECTED: {event.data.item.name}]`\n'
                        yield chunk_to_request(CHUNK_ID, tool_msg, 'reasoning', extracted_model)
                
                # 3. Standard Content (with Dynamic Tag Parsing)
                if isinstance(event.data, ResponseTextDeltaEvent):
                    if not stream_parser:
                        yield chunk_to_request(CHUNK_ID, event.data.delta, 'content', extracted_model)
                    else:
                        for text, chunk_type in stream_parser.process(event.data.delta):
                            yield chunk_to_request(CHUNK_ID, text, chunk_type, extracted_model)

            # --- SDK ORCHESTRATION EVENTS ---
            elif event.type == "run_item_stream_event":
                if event.name == "tool_called" and isinstance(event.item, ToolCallItem):
                    tool_name = event.item.tool_name
                    tool_names_by_id[event.item.call_id] = tool_name
                    args_str = str(event.item.raw_item.arguments)
                    yield chunk_to_request(CHUNK_ID, f'[`{tool_name}`_ARGS: {args_str}]\n', 'reasoning', extracted_model)

                elif event.name == "tool_output" and isinstance(event.item, ToolCallOutputItem):
                    tool_name = tool_names_by_id.get(event.item.call_id, "NONE")
                    output_str = str(event.item.output)
                    yield chunk_to_request(CHUNK_ID, f'**[`{tool_name}`_OUTPUT: {output_str}]**\n\n', 'reasoning', extracted_model)

        # --- STREAM CLEANUP ---
        if stream_parser:
            for text, chunk_type in stream_parser.flush():
                yield chunk_to_request(CHUNK_ID, text, chunk_type, extracted_model)

    except Exception as e:
        print(f"CRASH: {str(e)}")
        error_payload = {
            "error": {
                "message": f"Proxy Agent Error: {str(e)}",
                "type": "server_error"
            }
        }
        yield f"data: {json.dumps(error_payload)}\n\n"
        yield "data: [DONE]\n\n"
        return

    yield "data: [DONE]\n\n"
