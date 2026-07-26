import asyncio
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient


# ============================================================
# LOCATION OF CODEGUARD MCP SERVER
# ============================================================

CODEGUARD_DIR = Path(__file__).resolve().parent
MCP_SERVER_PATH = CODEGUARD_DIR / "mcp_server.py"


async def main():

    # ========================================================
    # 1. ASK USER WHICH PROJECT TO TEST
    # ========================================================

    project_path = input(
        "Enter the full path of the project you want to scan: "
    ).strip().strip('"')

    if not project_path:
        print("Error: Project path cannot be empty.")
        return

    project = Path(project_path)

    if not project.exists():
        print(f"Error: Project does not exist: {project_path}")
        return

    if not project.is_dir():
        print(f"Error: This is not a folder: {project_path}")
        return

    print(f"\nSelected project: {project}")


    # ========================================================
    # 2. CONNECT LANGCHAIN TO OUR MCP SERVER
    # ========================================================

    client = MultiServerMCPClient(
        {
            "codeguard": {

                "transport": "stdio",

                "command": "uv",

                "args": [
                    "run",
                    "--with",
                    "mcp",
                    "mcp",
                    "run",
                    str(MCP_SERVER_PATH),
                ],
            }
        }
    )


    # ========================================================
    # 3. LOAD MCP TOOLS INTO LANGCHAIN
    # ========================================================

    tools = await client.get_tools()

    print("\nAvailable MCP tools:")

    for tool in tools:
        print(f"- {tool.name}")


    # ========================================================
    # 4. FIND list_files AND read_file
    # ========================================================

    list_files_tool = next(
        tool
        for tool in tools
        if tool.name == "list_files"
    )

    read_file_tool = next(
        tool
        for tool in tools
        if tool.name == "read_file"
    )


    # ========================================================
    # 5. TEST list_files THROUGH LANGCHAIN
    # ========================================================

    print("\nTesting list_files...\n")

    files = await list_files_tool.ainvoke(
        {
            "project_path": str(project)
        }
    )

    print(files)


    # ========================================================
    # 6. ASK WHICH FILE TO READ
    # ========================================================

    file_path = input(
        "\nEnter a relative file path to read: "
    ).strip().strip('"')

    if not file_path:
        print("Error: File path cannot be empty.")
        return


    # ========================================================
    # 7. TEST read_file THROUGH LANGCHAIN
    # ========================================================

    print("\nTesting read_file...\n")

    content = await read_file_tool.ainvoke(
        {
            "project_path": str(project),

            "file_path": file_path
        }
    )


    # ========================================================
    # 8. DISPLAY FILE CONTENT
    # ========================================================

    print("\nFile content returned through LangChain:\n")

    print(content)


if __name__ == "__main__":
    asyncio.run(main())