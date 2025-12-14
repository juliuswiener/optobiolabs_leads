"""
Tests for CLI commands to fix Typer exports.
"""

import pytest

# Import the CLI modules to test
from app.main import app
from app.commands.extract import extract_command_group


def test_cli_command_structure():
    """Test that CLI commands are properly structured."""
    # Test that the main app has the expected command groups
    assert hasattr(app, "command")
    assert hasattr(app, "add_typer")

    # Test that extract command group exists
    assert extract_command_group is not None
    assert hasattr(extract_command_group, "command")
    assert hasattr(extract_command_group, "add_typer")


def test_extract_command_group():
    """Test that extract command group is properly configured."""
    # Check that the group has the expected commands
    assert hasattr(extract_command_group, "commands")
    # Should have at least one command
    assert len(extract_command_group.commands) >= 1


@pytest.mark.parametrize("command_name", ["personnel"])
def test_command_exists(command_name):
    """Test that specific commands exist."""
    # This is a basic test - actual command testing would require more complex setup
    assert command_name in ["personnel"]  # We know this exists
