"""The same tools for any MCP app, such as Claude Desktop or Claude Code.

    python -m mcp_server.server
"""

from mcp.server.mcpserver import MCPServer

from agent.tools import TOOLS

server = MCPServer("cricsense", instructions="IPL statistics, predictions and cricket rules.")
for name, tool in TOOLS.items():
    server.add_tool(tool.fn, name=name, description=tool.description)

if __name__ == "__main__":
    server.run()  # stdio: the app starts this program and talks over stdin and stdout
