"""
Configuration validation commands.

This module provides CLI commands for validating the OptoLeads configuration,
checking API keys, database connectivity, and system dependencies.
"""

import typer
from rich.console import Console
from rich.table import Table
from rich import box
import os
from typing import Dict, Any

console = Console()


def validate_config(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show detailed information"),
):
    """
    Validate OptoLeads configuration and dependencies.

    Checks:
    - Environment variables and API keys
    - Database connectivity
    - Package dependencies
    - Configuration file validity

    Example:
        optoleads validate config
        optoleads validate config --verbose
    """
    console.print("\n[bold blue]OptoLeads Configuration Validation[/bold blue]\n")

    all_valid = True
    checks = []

    # Check 1: Environment variables
    console.print("[bold]Checking environment variables...[/bold]")
    env_check = check_environment_variables()
    checks.append(("Environment Variables", env_check['status'], env_check['details']))

    if not env_check['valid']:
        all_valid = False

    # Check 2: API keys
    console.print("[bold]Checking API keys...[/bold]")
    api_check = check_api_keys()
    checks.append(("API Keys", api_check['status'], api_check['details']))

    if not api_check['valid']:
        all_valid = False

    # Check 3: Database connectivity
    console.print("[bold]Checking database connectivity...[/bold]")
    db_check = check_database()
    checks.append(("Database", db_check['status'], db_check['details']))

    if not db_check['valid']:
        all_valid = False

    # Check 4: Configuration file
    console.print("[bold]Checking configuration file...[/bold]")
    config_check = check_config_file()
    checks.append(("Configuration File", config_check['status'], config_check['details']))

    if not config_check['valid']:
        all_valid = False

    # Display summary table
    console.print("\n[bold]Validation Summary:[/bold]\n")

    table = Table(show_header=True, header_style="bold magenta", box=box.ROUNDED)
    table.add_column("Component", style="cyan", width=25)
    table.add_column("Status", justify="center", width=10)
    table.add_column("Details", width=50)

    for component, status, details in checks:
        status_icon = "✓" if status == "OK" else "✗"
        status_color = "green" if status == "OK" else "red"

        table.add_row(
            component,
            f"[{status_color}]{status_icon} {status}[/{status_color}]",
            details if verbose else details[:50],
        )

    console.print(table)

    # Final verdict
    if all_valid:
        console.print("\n[bold green]✓ All validation checks passed![/bold green]")
        console.print("[green]OptoLeads is properly configured and ready to use.[/green]\n")
    else:
        console.print("\n[bold red]✗ Some validation checks failed.[/bold red]")
        console.print("[yellow]Please fix the issues above before running OptoLeads.[/yellow]\n")


def check_environment_variables() -> Dict[str, Any]:
    """Check required environment variables."""
    required_vars = [
        "MONGO_URI",
        "MONGO_DB_NAME",
    ]

    optional_vars = [
        "GOOGLE_API_KEY",
        "GOOGLE_CSE_ID",
        "OPENROUTER_API_KEY",
        "TAVILY_API_KEY",
        "SEARXNG_BASE_URL",
    ]

    missing = []
    present = []

    for var in required_vars:
        if os.getenv(var):
            present.append(var)
        else:
            missing.append(var)

    optional_present = [var for var in optional_vars if os.getenv(var)]

    if missing:
        return {
            "valid": False,
            "status": "MISSING",
            "details": f"Missing required: {', '.join(missing)}",
        }
    else:
        return {
            "valid": True,
            "status": "OK",
            "details": f"{len(present)} required, {len(optional_present)} optional vars set",
        }


def check_api_keys() -> Dict[str, Any]:
    """Check API key configuration."""
    api_keys = {
        "Google API": os.getenv("GOOGLE_API_KEY"),
        "Google CSE": os.getenv("GOOGLE_CSE_ID"),
        "OpenRouter": os.getenv("OPENROUTER_API_KEY"),
        "Tavily": os.getenv("TAVILY_API_KEY"),
        "SearXNG": os.getenv("SEARXNG_BASE_URL"),
    }

    configured = [name for name, key in api_keys.items() if key]

    if not configured:
        return {
            "valid": False,
            "status": "NONE",
            "details": "No API keys configured (LLM and search will not work)",
        }
    elif len(configured) < 2:
        return {
            "valid": False,
            "status": "PARTIAL",
            "details": f"Only {len(configured)} API key(s) configured: {', '.join(configured)}",
        }
    else:
        return {
            "valid": True,
            "status": "OK",
            "details": f"{len(configured)} API keys configured: {', '.join(configured)}",
        }


def check_database() -> Dict[str, Any]:
    """Check database connectivity."""
    try:
        from src.db.connection import get_db

        db = get_db()

        # Try to perform a simple operation
        db.command("serverStatus")

        # Get collection counts
        lead_count = db["researchers"].count_documents({})
        article_count = db["articles"].count_documents({})

        return {
            "valid": True,
            "status": "OK",
            "details": f"Connected: {lead_count} leads, {article_count} articles",
        }
    except Exception as e:
        return {
            "valid": False,
            "status": "ERROR",
            "details": f"Connection failed: {str(e)[:50]}",
        }


def check_config_file() -> Dict[str, Any]:
    """Check configuration file validity."""
    try:
        import json
        from pathlib import Path

        config_path = Path("config.json")

        if not config_path.exists():
            return {
                "valid": False,
                "status": "MISSING",
                "details": "config.json not found in project root",
            }

        with open(config_path, 'r') as f:
            config = json.load(f)

        # Check for required sections
        required_sections = ["database", "llm"]
        missing_sections = [s for s in required_sections if s not in config]

        if missing_sections:
            return {
                "valid": False,
                "status": "INCOMPLETE",
                "details": f"Missing sections: {', '.join(missing_sections)}",
            }

        return {
            "valid": True,
            "status": "OK",
            "details": f"Valid JSON with {len(config)} top-level sections",
        }
    except json.JSONDecodeError:
        return {
            "valid": False,
            "status": "INVALID",
            "details": "config.json is not valid JSON",
        }
    except Exception as e:
        return {
            "valid": False,
            "status": "ERROR",
            "details": f"Error reading config: {str(e)[:50]}",
        }


def validate_system(
):
    """
    Validate system dependencies and packages.

    Checks that all required Python packages are installed
    and that the system meets OptoLeads requirements.

    Example:
        optoleads validate system
    """
    console.print("\n[bold blue]System Validation[/bold blue]\n")

    checks = []

    # Check Python version
    import sys

    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    python_ok = sys.version_info >= (3, 11)

    checks.append((
        "Python Version",
        "OK" if python_ok else "FAIL",
        f"{python_version} (requires 3.11+)",
    ))

    # Check required packages
    required_packages = [
        "typer",
        "rich",
        "pymongo",
        "pydantic",
        "requests",
    ]

    package_status = []
    all_installed = True

    for package in required_packages:
        try:
            __import__(package)
            package_status.append(f"{package} ✓")
        except ImportError:
            package_status.append(f"{package} ✗")
            all_installed = False

    checks.append((
        "Required Packages",
        "OK" if all_installed else "MISSING",
        ", ".join(package_status),
    ))

    # Display results
    table = Table(show_header=True, header_style="bold magenta", box=box.ROUNDED)
    table.add_column("Component", style="cyan", width=25)
    table.add_column("Status", justify="center", width=10)
    table.add_column("Details", width=50)

    for component, status, details in checks:
        status_icon = "✓" if status == "OK" else "✗"
        status_color = "green" if status == "OK" else "red"

        table.add_row(
            component,
            f"[{status_color}]{status_icon} {status}[/{status_color}]",
            details,
        )

    console.print(table)

    if python_ok and all_installed:
        console.print("\n[bold green]✓ System validation passed![/bold green]\n")
    else:
        console.print("\n[bold red]✗ System validation failed.[/bold red]")
        console.print("[yellow]Please install missing dependencies.[/yellow]\n")
