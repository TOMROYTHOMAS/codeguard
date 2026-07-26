import json
import os
from datetime import datetime
from pathlib import Path

from mcp.server.fastmcp import FastMCP


# ============================================================
# 1. CREATE CODEGUARD MCP SERVER
# ============================================================

mcp = FastMCP("CodeGuard")
DATA_DIR = Path(__file__).parent / "data"

ISSUES_FILE = DATA_DIR / "issues.json"

# ============================================================
# 2. SUPPORTED SOURCE CODE FILES
# ============================================================

# Key   = file extension
# Value = programming language

CODE_EXTENSIONS = {
    # Python
    ".py": "Python",

    # C / C++ / Arduino
    ".c": "C",
    ".h": "C/C++ Header",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++ Header",
    ".ino": "Arduino",

    # Dart / Flutter
    ".dart": "Dart",

    # JavaScript / TypeScript
    ".js": "JavaScript",
    ".jsx": "JavaScript JSX",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript JSX",

    # Java / Kotlin
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin Script",

    # C#
    ".cs": "C#",

    # Go
    ".go": "Go",

    # Rust
    ".rs": "Rust",

    # PHP
    ".php": "PHP",

    # Ruby
    ".rb": "Ruby",

    # Swift
    ".swift": "Swift",

    # Shell
    ".sh": "Shell",
    ".bash": "Bash",
    ".zsh": "Zsh",
    ".ps1": "PowerShell",

    # Web
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sass": "Sass",

    # Database
    ".sql": "SQL",
    #jupiter nkbk
    ".ipynb": "Jupyter Notebook"
}


# ============================================================
# 3. SUPPORTED DOCUMENTATION FILES
# ============================================================

DOC_EXTENSIONS = {
    ".md": "Markdown",
    ".txt": "Text",
    ".rst": "reStructuredText",
    ".adoc": "AsciiDoc",
}


# ============================================================
# 4. SUPPORTED CONFIGURATION FILES
# ============================================================

CONFIG_EXTENSIONS = {
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".ini": "INI",
    ".cfg": "Config",
    ".conf": "Config",
    ".properties": "Properties",
}


# ============================================================
# 5. SPECIAL FILES
# ============================================================

# Some important project files do not have normal extensions.

SPECIAL_FILES = {
    "dockerfile": ("config", "Docker"),
    "makefile": ("config", "Makefile"),
    "procfile": ("config", "Procfile"),
    "gemfile": ("config", "Ruby/Bundler"),
    "rakefile": ("code", "Ruby"),
}


# ============================================================
# 6. DIRECTORIES CODEGUARD SHOULD IGNORE
# ============================================================

# These folders usually contain:
#
# - dependencies
# - virtual environments
# - generated files
# - caches
# - version-control internals
#
# They should normally NOT be reviewed as project source code.

IGNORED_DIRECTORIES = {
    # Version control
    ".git",
    ".svn",
    ".hg",

    # Python
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",

    # JavaScript / Node
    "node_modules",

    # Flutter / Dart
    ".dart_tool",

    # IDE/editor metadata
    ".idea",
    ".vscode",

    # Build/generated output
    "build",
    "dist",
    "target",
    "coverage",
    ".next",
    ".nuxt",

    # Java/Gradle
    ".gradle",

    # Apple/Xcode
    "deriveddata",
}


# ============================================================
# 7. VALIDATE PROJECT PATH
# ============================================================

def _get_project_root(project_path: str) -> Path:
    """
    Validate and return the project directory selected by the caller.

    The MCP server does not contain a hardcoded project path.

    This means the same server can inspect different projects
    without changing this Python file.
    """

    if not project_path or not project_path.strip():
        raise ValueError(
            "project_path cannot be empty."
        )

    project_root = Path(
        project_path
    ).expanduser().resolve()

    if not project_root.exists():
        raise FileNotFoundError(
            f"Project folder does not exist: {project_path}"
        )

    if not project_root.is_dir():
        raise NotADirectoryError(
            f"Project path is not a directory: {project_path}"
        )

    return project_root


# ============================================================
# 8. CHECK WHETHER A PATH IS INSIDE AN IGNORED DIRECTORY
# ============================================================

def _contains_ignored_directory(
    relative_path: Path
) -> bool:
    """
    Check whether any directory in a relative path
    is one of CodeGuard's ignored directories.
    """

    # parts[:-1] means:
    #
    # Check directory names only.
    #
    # For:
    #
    # src/services/api.py
    #
    # parts[:-1] is:
    #
    # ("src", "services")

    directory_parts = relative_path.parts[:-1]

    return any(
        part.lower() in IGNORED_DIRECTORIES
        for part in directory_parts
    )


# ============================================================
# 9. CLASSIFY FILE
# ============================================================

def _classify_file(
    path: Path
) -> tuple[str, str] | None:
    """
    Classify a supported file.

    Possible types:

        code
        doc
        config

    Returns:

        (type, language_or_format)

    Returns None if the file is unsupported.
    """

    extension = path.suffix.lower()

    filename = path.name.lower()


    # ----------------------------
    # Source code
    # ----------------------------

    if extension in CODE_EXTENSIONS:
        return (
            "code",
            CODE_EXTENSIONS[extension]
        )


    # ----------------------------
    # Documentation
    # ----------------------------

    if extension in DOC_EXTENSIONS:
        return (
            "doc",
            DOC_EXTENSIONS[extension]
        )


    # ----------------------------
    # Configuration
    # ----------------------------

    if extension in CONFIG_EXTENSIONS:
        return (
            "config",
            CONFIG_EXTENSIONS[extension]
        )


    # ----------------------------
    # Special filename
    # ----------------------------

    if filename in SPECIAL_FILES:
        return SPECIAL_FILES[filename]


    # Unsupported file
    return None


# ============================================================
# 10. BUILD A SAFE FILE PATH
# ============================================================

def _get_safe_file_path(
    project_root: Path,
    file_path: str
) -> Path:
    """
    Resolve a file safely inside the selected project.

    file_path must be relative to project_root.

    Directory traversal outside the selected project
    is rejected.
    """

    if not file_path or not file_path.strip():
        raise ValueError(
            "file_path cannot be empty."
        )

    relative_path = Path(file_path)


    # The project root is already provided separately.
    #
    # Therefore file_path should NOT be another
    # absolute Windows/Linux path.

    if relative_path.is_absolute():
        raise ValueError(
            "file_path must be relative to the selected project."
        )


    target = (
        project_root / relative_path
    ).resolve()


    # Security check:
    #
    # Make sure the resolved target still belongs
    # to the selected project.

    try:
        target.relative_to(project_root)

    except ValueError:
        raise ValueError(
            "Access outside the selected project is not allowed: "
            f"{file_path}"
        )


    return target


#load issue
def load_issues():

    if not ISSUES_FILE.exists():
        return []

    with open(
        ISSUES_FILE,
        "r",
        encoding="utf-8"
    ) as f:
        return json.load(f)


def save_issues(issues):

    DATA_DIR.mkdir(exist_ok=True)

    with open(
        ISSUES_FILE,
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(
            issues,
            f,
            indent=4
        )


# ============================================================
# 11. MCP TOOL — LIST FILES
# ============================================================

@mcp.tool()
def list_files(
    project_path: str
) -> list[dict]:
    """
    Discover supported files inside a software project.

    The project root is supplied dynamically by the caller.

    The tool recursively searches the selected project,
    including its normal subdirectories.

    Dependency folders, virtual environments, caches,
    version-control data, and generated build folders
    are ignored.

    Returns information including:

    - relative file path
    - file type
    - detected programming language or file format
    """

    project_root = _get_project_root(
        project_path
    )

    results = []


    # os.walk() is used instead of rglob("*").
    #
    # Important advantage:
    #
    # We can remove ignored directories BEFORE Python
    # enters them.
    #
    # This prevents scanning thousands of files inside:
    #
    # .venv
    # node_modules
    # .git
    # build
    # etc.

    for current_root, directories, filenames in os.walk(
        project_root
    ):

        # Modify directories IN PLACE.
        #
        # os.walk() will therefore never enter
        # ignored directories.

        directories[:] = [
            directory
            for directory in directories
            if directory.lower()
            not in IGNORED_DIRECTORIES
        ]


        current_directory = Path(
            current_root
        )


        for filename in filenames:

            file_path = (
                current_directory / filename
            )


            classification = _classify_file(
                file_path
            )


            # Ignore unsupported files.

            if classification is None:
                continue


            file_type, language = classification


            relative_path = file_path.relative_to(
                project_root
            )


            results.append(
                {
                    "file_path":
                        relative_path.as_posix(),

                    "type":
                        file_type,

                    "language":
                        language,
                }
            )


    # Sort results alphabetically so the output
    # is predictable and easy to inspect.

    results.sort(
        key=lambda item:
            item["file_path"].lower()
    )


    return results


# ============================================================
# 12. MCP TOOL — READ FILE
# ============================================================

@mcp.tool()
def read_file(
    project_path: str,
    file_path: str
) -> str:
    """
    Read one supported text-based file from
    the project selected by the caller.

    project_path identifies the selected project root.

    file_path must be a relative path returned by
    list_files().
    """

    # ----------------------------
    # Validate project
    # ----------------------------

    project_root = _get_project_root(
        project_path
    )


    # ----------------------------
    # Resolve requested file safely
    # ----------------------------

    target = _get_safe_file_path(
        project_root,
        file_path
    )


    # ----------------------------
    # Make sure file exists
    # ----------------------------

    if not target.exists():
        raise FileNotFoundError(
            f"File not found: {file_path}"
        )


    # ----------------------------
    # Make sure it is actually a file
    # ----------------------------

    if not target.is_file():
        raise ValueError(
            f"Path is not a file: {file_path}"
        )


    # ----------------------------
    # Check ignored directories
    # ----------------------------

    relative_path = target.relative_to(
        project_root
    )


    if _contains_ignored_directory(
        relative_path
    ):
        raise ValueError(
            "Access to ignored project directory "
            f"is not allowed: {file_path}"
        )


    # ----------------------------
    # Only read supported files
    # ----------------------------

    classification = _classify_file(
        target
    )


    if classification is None:
        raise ValueError(
            f"Unsupported file type: {target.name}"
        )


    # ----------------------------
    # Read file as text
    # ----------------------------

    try:
        if target.suffix.lower() == ".ipynb":
            notebook = json.loads(
                target.read_text(
                    encoding="utf-8",
                    errors="replace"
                )
            )
            sections = []
            for index, cell in enumerate(notebook.get("cells", []), start=1):
                cell_type = str(cell.get("cell_type", "unknown")).lower()
                source = cell.get("source", [])
                if isinstance(source, list):
                    rendered = "".join(str(part) for part in source)
                else:
                    rendered = str(source)

                rendered = rendered.strip()
                if not rendered:
                    continue

                label = "Markdown Cell" if cell_type == "markdown" else "Code Cell"
                sections.append(f"{label} {index}\n{rendered}")

            if sections:
                return (
                    f"Notebook: {file_path}\n\n"
                    + "\n\n".join(sections)
                )
            return f"Notebook: {file_path}\n\n[No readable cells found.]"

        return target.read_text(
            encoding="utf-8",
            errors="replace"
        )

    except json.JSONDecodeError:
        return (
            f"Notebook: {file_path}\n\n"
            "[Unable to parse notebook contents as JSON.]"
        )
    except OSError as error:
        raise OSError(
            f"Could not read file '{file_path}': {error}"
        )


@mcp.tool()
def flag_issue(
    project_path: str,
    file_path: str,
    severity: str,
    category: str,
    description: str,
    evidence: str,
    line_number: int | None = None,
    review_id: str | None = None,
) -> dict:
    """
    Record a verified issue discovered during code review.
    """

    project_root = _get_project_root(project_path)

    target = _get_safe_file_path(
        project_root,
        file_path
    )

    if not target.exists():
        raise FileNotFoundError(
            f"File not found: {file_path}"
        )

    severity = severity.lower().strip()

    if severity not in {
        "critical",
        "high",
        "medium",
        "low",
        "info",
    }:
        raise ValueError(
            "Severity must be one of: critical, high, medium, low, info."
        )

    issues = load_issues()

    # -----------------------------------------
    # Prevent duplicate issues
    # -----------------------------------------

    for existing in issues:

        if (
            existing.get("file_path") == file_path
            and existing.get("line_number") == line_number
            and existing.get("description") == description
            and existing.get("category") == category
        ):

            return {
                "status": "duplicate",
                "message": "Issue already exists.",
                "issue_id": existing.get("issue_id")
            }

    # -----------------------------------------
    # Generate IDs
    # -----------------------------------------

    issue_number = len(issues) + 1

    issue_id = f"ISSUE-{issue_number:04d}"

    review_id = review_id or os.getenv("CODEGUARD_REVIEW_ID")

    if not review_id:
        review_id = datetime.now().strftime(
            "REVIEW-%Y%m%d-%H%M%S"
        )

    # -----------------------------------------
    # Create issue
    # -----------------------------------------

    issue = {

        "issue_id": issue_id,

        "review_id": review_id,

        "project_path": str(project_root),

        "file_path": file_path,

        "line_number": line_number,

        "severity": severity,

        "category": category,

        "description": description,

        "evidence": evidence,

        "created_at": datetime.now().isoformat()
    }

    issues.append(issue)

    save_issues(issues)

    return {
        "status": "success",
        "message": "Issue recorded successfully.",
        "issue_id": issue_id
    }
# ============================================================
# 13. START MCP SERVER
# ============================================================

if __name__ == "__main__":
    mcp.run()



