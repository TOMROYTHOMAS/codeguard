import asyncio
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient

import mcp_server


# ============================================================
# 1. LOAD ENVIRONMENT VARIABLES
# ============================================================

load_dotenv()


# ============================================================
# 2. FIND THE CODEGUARD MCP SERVER
# ============================================================

CODEGUARD_DIR = Path(__file__).resolve().parent

MCP_SERVER_PATH = CODEGUARD_DIR / "mcp_server.py"


def _looks_like_full_review(query: str) -> bool:
    lowered = query.lower()
    review_terms = {
        "review",
        "inspect",
        "analyze",
        "all files",
        "every file",
        "entire project",
        "full project",
        "all the folder",
        "all folders",
        "complete project",
        "folder",
    }
    return any(term in lowered for term in review_terms)


def _collect_project_context(project: Path) -> tuple[list[dict], str]:
    discovered_files = mcp_server.list_files(str(project))

    context_parts = []
    for file_info in discovered_files:
        file_path = file_info["file_path"]
        try:
            content = mcp_server.read_file(str(project), file_path)
            cleaned = content.strip() or "[empty file]"
        except Exception as exc:  # pragma: no cover - defensive branch
            cleaned = f"[Could not read file: {exc}]"

        context_parts.append(
            f"=== File: {file_path} ({file_info['language']}) ===\n{cleaned}"
        )

    joined_context = "\n\n".join(context_parts)
    if not joined_context:
        joined_context = "No supported files were found in this project."

    return discovered_files, joined_context


def _write_review_report(
    project: Path,
    review_id: str,
    files: list[dict],
    issues: list[dict],
) -> Path:
    reports_dir = CODEGUARD_DIR / "reports"
    reports_dir.mkdir(exist_ok=True)

    severity_counts = {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }
    category_counts = {}

    for issue in issues:
        severity = issue.get("severity", "info").lower()
        severity_counts[severity] = severity_counts.get(severity, 0) + 1

        category = issue.get("category", "unknown")
        category_counts[category] = category_counts.get(category, 0) + 1

    report_lines = [
        "# CodeGuard Review Report",
        "",
        f"- Review ID: {review_id}",
        f"- Project: {project}",
        f"- Files Reviewed: {len(files)}",
        f"- Issues Found: {len(issues)}",
        f"- Critical: {severity_counts['critical']}",
        f"- High: {severity_counts['high']}",
        f"- Medium: {severity_counts['medium']}",
        f"- Low: {severity_counts['low']}",
        f"- Info: {severity_counts['info']}",
        "",
        "## Summary",
        "",
        f"This review inspected {len(files)} supported files and recorded {len(issues)} verified issues.",
        "",
        "## Findings",
        "",
    ]

    if issues:
        for issue in issues:
            report_lines.append(
                f"- [{issue.get('file_path', 'unknown')}] {issue.get('severity', 'info').upper()} | {issue.get('category', 'unknown')} | {issue.get('description', 'No description')}"
            )
    else:
        report_lines.append("- No issues were recorded during this review.")

    report_path = reports_dir / "review.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    return report_path


async def main():

    # ========================================================
    # 3. ASK USER WHICH PROJECT CODEGUARD SHOULD WORK WITH
    # ========================================================

    project_path = input(
        "Enter the full path of the project: "
    ).strip().strip('"')

    if not project_path:
        print("Error: Project path cannot be empty.")
        return

    project = Path(project_path).resolve()

    if not project.exists():
        print(f"Error: Project does not exist: {project}")
        return

    if not project.is_dir():
        print(f"Error: Path is not a folder: {project}")
        return

    print(f"\nSelected project: {project}")

    review_id = os.getenv("CODEGUARD_REVIEW_ID") or f"REVIEW-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    os.environ["CODEGUARD_REVIEW_ID"] = review_id
    print(f"Active review ID: {review_id}")

    # ========================================================
    # 4. CONNECT TO OUR MCP SERVER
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
    # 5. LOAD MCP TOOLS
    # ========================================================

    tools = await client.get_tools()

    print("\nMCP tools available to the agent:")

    for tool in tools:
        print(f"- {tool.name}")

    # ========================================================
    # 6. CREATE THE LLM
    # ========================================================

    model = ChatOpenAI(
        model="gpt-5.4-nano",
        temperature=0
    )

    # ========================================================
    # 7. CREATE THE AI AGENT
    # ========================================================

    system_prompt = f"""
You are CodeGuard, an AI Software Engineering Assistant that works with software projects.

The currently selected project is:

{project}

The active review ID for this session is:

{review_id}

You have MCP tools available for accessing this project.

===========================================================
AVAILABLE TOOLS
===========================================================

1. list_files(project_path)

Use this tool whenever you need to discover files in the project.

If you do not know where a file is located, always call list_files first.

-----------------------------------------------------------

2. read_file(project_path, file_path)

Use this tool whenever you need the contents of a file.

file_path MUST always be relative to the selected project.

Correct:

main.py
src/app.py
backend/routes/auth.py

Incorrect:

{project}/main.py
C:\\Users\\User\\Project\\main.py

Never invent file contents.

Always read the file before answering questions about it.

-----------------------------------------------------------

3. flag_issue(
    project_path,
    file_path,
    severity,
    category,
    description,
    evidence,
    line_number,
    review_id
)

Use this tool ONLY after you have confirmed a genuine issue by reading the file.

Never call flag_issue based on assumptions.

===========================================================
PROJECT PATH RULES
===========================================================

For every MCP tool call that requires project_path,
always use exactly this project path:

{project}

Never modify this path.

===========================================================
GENERAL RULES
===========================================================

Never invent code.

Never invent file contents.

Never assume a file exists.

If information is required from a file,
always call read_file before answering.

If you don't know which file contains the information,
call list_files first.

Only answer using information confirmed by the available tools.

===========================================================
CODE REVIEW RULES
===========================================================

When reviewing source code, look for:

• Syntax errors

• Runtime errors

• Logic bugs

• Security vulnerabilities

• Missing validation

• Poor exception handling

• Resource leaks

• Code duplication

• Performance problems

• TODO or FIXME comments

• Documentation issues

• Configuration mistakes

Only report issues that are supported by evidence from the file.

===========================================================
USING flag_issue()
===========================================================

Call flag_issue only when ALL of these are true:

1. You have already read the file.

2. You found a real issue.

3. You can explain why it is an issue.

4. You have evidence from the code.

Never create issues based on guesses.

===========================================================
SEVERITY
===========================================================

Use exactly one of:

critical
high
medium
low
info

Examples

critical

- SQL injection
- Remote code execution
- Authentication bypass
- Data loss
- Application cannot start

high

- Memory leaks
- Resource leaks
- Incorrect authorization
- Missing transaction handling

medium

- Missing exception handling
- Incorrect logic
- Missing validation
- Resource management problems
- Poor error handling

low

- Documentation improvements
- TODO comments
- Naming improvements
- Minor code quality issues

info

- Suggestions
- Refactoring ideas
- TODO/FIXME follow-up

===========================================================
CATEGORY
===========================================================

Use one of these categories whenever appropriate:

syntax_error
runtime_error
logic_error
security
performance
resource_management
configuration
documentation
dependency
best_practice
todo_fixme

===========================================================
DESCRIPTION
===========================================================

The description should clearly explain the issue.

Example:

"The database connection is opened but never closed."

===========================================================
EVIDENCE
===========================================================

Evidence should explain what in the code proves the issue.

Example:

"The function creates sqlite3.connect() but never calls close()."

===========================================================
LINE NUMBER
===========================================================

If possible, include the exact line number.

If no specific line exists, use None.

===========================================================
WHEN ANSWERING USERS
===========================================================

For normal questions:

- Read the required files.
- Answer clearly.
- Never invent information.

For code reviews:

1. Discover files if necessary.
2. Read the relevant files.
3. Analyse the code carefully.
4. Call flag_issue for every verified issue.
5. Give the user a clear summary of the findings.

===========================================================
MOST IMPORTANT RULES
===========================================================

Always use MCP tools.

Never invent files.

Never invent code.

Never invent issues.

Always provide evidence.

Only record verified issues.
"""

    agent = create_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt
    )

    # ========================================================
    # 8. ASK USER WHAT THEY WANT
    # ========================================================

    query = input(
        "\nWhat do you want CodeGuard to do? "
    ).strip()

    if not query:
        print("Error: Query cannot be empty.")
        return

    review_is_full = _looks_like_full_review(query)
    if review_is_full:
        mcp_server.save_issues([])
        discovered_files, project_context = _collect_project_context(project)
        user_message = (
            f"{query}\n\n"
            "I have already collected the contents of every supported file in the project. "
            "Review the full project context carefully and record verified issues.\n\n"
            f"Active review ID: {review_id}\n\n"
            "=== PROJECT CONTEXT ===\n"
            f"{project_context}"
        )
    else:
        discovered_files = []
        user_message = query

    # ========================================================
    # 9. SEND THE REQUEST TO THE AGENT
    # ========================================================

    result = await agent.ainvoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": user_message,
                }
            ]
        }
    )

    # ========================================================
    # 10. DISPLAY THE FINAL AI RESPONSE
    # ========================================================

    print("\n================ CODEGUARD ================\n")

    final_message = result["messages"][-1]

    print(final_message.content)

    if review_is_full:
        issues = mcp_server.load_issues()
        report_path = _write_review_report(project, review_id, discovered_files, issues)
        print(f"\nMarkdown review report written to: {report_path}")


if __name__ == "__main__":
    asyncio.run(main())