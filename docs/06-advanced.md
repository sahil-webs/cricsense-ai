# Step 6: next ball and MCP

## 1. Next-ball model

Goal: the chance of a dot, one, two or three, four, six, wicket or extra.

| Model | Log loss on 2023-24 (lower is better) |
|---|---|
| Same guess every ball | 1.637 |
| Match situation (logistic regression) | 1.595 |
| Neural network on the last 24 balls | 1.582 |

- A **GRU** is a neural network that reads a sequence one item at a time and keeps a memory. Here it reads balls.
- An **embedding** gives each player 12 numbers, learned in training. Players who get similar results end up close together.
- **Transformers**, the T in GPT, look at the whole sequence at once and learn which parts matter. They need much more data.

**What this means:** the neural network is better, but only slightly, because one ball is mostly chance. We use the
simple model in the app. It avoids adding PyTorch, a very large package, for a small gain.

The comparison is not perfectly equal: the network also sees who is batting and bowling.

## 2. MCP server

**MCP** (Model Context Protocol) is a standard way to offer tools to AI apps, like a USB port for AI. Write the tools
once, and any MCP app can use them.

`mcp_server/server.py` is about 10 lines, because it reuses the agent's `TOOLS` list. To use it in Claude Desktop, add
this to its configuration file, with your own paths, and restart the app:

```json
{"mcpServers": {"cricsense": {
  "command": "C:\\path\\to\\cricsense-ai\\.venv\\Scripts\\python.exe",
  "args": ["-m", "mcp_server.server"],
  "env": {"PYTHONPATH": "C:\\path\\to\\cricsense-ai"}}}}
```

## 3. Interview questions

**When is deep learning worth it?** When there is lots of data and a pattern simple models miss. Compare first, then
decide if the gain pays for the cost.

**Why is the next ball so hard to predict?** It is mostly chance. A good model gives honest probabilities, not one answer.

**MCP or a normal API?** An API is for programs whose developers read your docs. With MCP, an AI app can discover the
tools and their descriptions by itself.

**How does the agent differ from the MCP server?** The agent includes the LLM and makes decisions. The MCP server only
offers tools; the other app's LLM decides.

## 4. Left out of the 15-day plan

The tiny GPT, a second RAG framework and the Power BI page. Add them later if a job asks for them.
