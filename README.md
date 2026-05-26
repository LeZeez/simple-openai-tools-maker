# Simple OAI Tools Maker
An OpenAI-compatible proxy server that wraps requests in an agentic layer, making tools easier to create and integrate.

# Notes
> This project was made for my personal use, but I'm publishing it because why not?

> I always found making tools annoying and kind of hard, especially because I only know python, so I made this simple app so I can literally create python functions and that's it!

> This project is NOT intended for production use

> I can proudly say that this spaghetti of a code is 90% written by me! But this README is mostly written by AI tho lol

> Enjoy!

## Features

- **OpenAI Compatible:** Implements `/v1/chat/completions` and `/v1/models` endpoints.
- **Agentic Wrapper:** Routes requests through the `openai-agents` framework, allowing for complex multi-step reasoning and tool usage.
- **Reasoning Extraction:** Automatically parses thinking/reasoning tags (e.g., `<think>...</think>`) and maps them to OpenAI's `reasoning_content` field.
- **Tool Visibility:** Injects tool call information and outputs directly into the reasoning stream for better transparency.
- **Dynamic Routing:** Supports proxying to any target base URL by including it in the request path.
- **Automatic Configuration:** Automatically generates a `config.yaml` from a template on the first run.


### Special Parameters

- `thinking_tags`: (Optional) A list of two strings `[start_tag, end_tag]` used to extract reasoning content from the model's output if it doesn't natively output reasoning blocks.

## Usage

Point your OpenAI-compatible client to the proxy

**Endpoint Format:**
`http://<proxy-host>:<proxy-port>/<target-base-url>/v1`

Important: `<target-base-url>` must be without the `/v1` !!!

**Examples:**

OpenAI API
> http://127.0.0.1:8000/https://api.openai.com/v1

Claude API
> http://127.0.0.1:8000/https://api.anthropic.com/v1

Gemini API (included this one because it's a little confusing)
> http://127.0.0.1:8000/https://generativelanguage.googleapis.com/v1alpha/openai/v1

## Setup

1.  **Clone the repository:**
    ```bash
    git clone https://github.com/LeZeez/simple-openai-tools-maker.git
    cd rp-randomizer-ready
    ```

2.  **Install dependencies:**
    It is recommended to use a virtual environment.
    ```bash
    python -m venv venv
    source venv/bin/activate  # On Windows: venv\Scripts\activate
    pip install -r requirements.txt
    ```

3.  **Run the server:**
    ```bash
    python main.py
    ```
    The server will start on `127.0.0.1:8000` by default (configurable in `config.yaml`).

## Configuration

On the first run, `config.yaml` will be created from `config.example.yaml`. You can modify it to change the host and port:

```yaml
host: 127.0.0.1
port: 8000
```

### Example with `curl`:

To proxy a request to OpenRouter:

```bash
curl http://localhost:8000/https://openrouter.ai/api/v1/chat/completions \
  -H "Authorization: Bearer $YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "openai/gpt-4o",
    "messages": [{"role": "user", "content": "Hello!"}],
    "thinking_tags": ["<think>", "</think>"]
  }'
```

