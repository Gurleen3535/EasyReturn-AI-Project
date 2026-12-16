# This file tests the connectivity and functionality of the MCP servers and their tools.
import asyncio
import sys

from langchain_mcp_adapters.client import MultiServerMCPClient
from src.config import DB_PATH, PROJECT_ROOT

MCP_SERVER_PATH = PROJECT_ROOT / "src" / "agent" / "mcp_server.py"


async def test_server(name, config):
    print(f"\n--- Testing {name} MCP server ---")

    try:
        client = MultiServerMCPClient(config)
        tools = await client.get_tools()

        print("SUCCESS! Tools found:")
        for tool in tools:
            print("-", tool.name)

    except BaseException as error:
        print("FAILED:", repr(error))

        if isinstance(error, BaseExceptionGroup):
            for sub_error in error.exceptions:
                print("Inner error:", repr(sub_error))
                if isinstance(sub_error, BaseExceptionGroup):
                    for nested in sub_error.exceptions:
                        print("Nested error:", repr(nested))


async def main():
    await test_server("SQLite", {
        "sqlite": {
            "transport": "stdio",
            "command": "uvx",
        "args": [
    "--with", "mcp<2",
    "mcp-server-sqlite",
    "--db-path", str(DB_PATH)],
        }
    })

    await test_server("EasyReturn", {
        "returns": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(MCP_SERVER_PATH)],
        }
    })


if __name__ == "__main__":
    asyncio.run(main())