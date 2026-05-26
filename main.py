from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from openai import OpenAI

app = FastAPI()
    
from main_agent import generate_streaming_response, generate_static_response
@app.post("/{target_base_url:path}/v1/chat/completions")
async def chat_completions(target_base_url: str, request: Request):
    auth_header = request.headers.get("Authorization", "")
    api_key = auth_header.replace("Bearer ", "") 
    base_url = f"{target_base_url}/v1"
    body = await request.json()
    is_stream = body.get("stream", False) 
    
    if is_stream:
        return StreamingResponse(
            generate_streaming_response(base_url, api_key, body), 
            media_type="text/event-stream"
        )
    else:
        static_result = await generate_static_response(base_url, api_key, body)
        return static_result

@app.get("/{target_base_url:path}/v1/models")
async def fetch_models(target_base_url: str, request: Request):
    print("SUCCESS")
    auth_header = request.headers.get("Authorization", "")
    api_key = auth_header.replace("Bearer ", "") 
    base_url = f"{target_base_url}/v1"
    client = OpenAI(base_url=base_url, api_key=api_key)
    return client.models.list().model_dump()
    
if __name__ == "__main__":
    from internal.config_handler import config_yaml_init
    config_yaml = config_yaml_init()
    host, port = config_yaml['host'], config_yaml['port']
    import uvicorn
    uvicorn.run(app, host=host, port=port)
