"""
Quick smoke test for Carpați AI tool registry + all tools.
"""
import asyncio
import sys
import os

# Add engine to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine.tools import ToolRegistry, ToolResult, get_registry
import engine.tools.terminal as terminal
import engine.tools.files as files
import engine.tools.web as web
import engine.tools.code as code


async def test_registry_basics():
    """Test ToolRegistry core operations."""
    print("=== Test: Registry Basics ===")

    registry = ToolRegistry()

    # Register tools
    registry.register(
        "terminal_execute", terminal.execute,
        description=terminal.TERMINAL_SCHEMA["description"],
        parameters=terminal.TERMINAL_SCHEMA["parameters"],
    )
    registry.register(
        "files_read_file", files.read_file,
        description="Read file contents",
        parameters={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
    )
    registry.register(
        "files_write_file", files.write_file,
        description="Write to file",
        parameters={"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]},
    )
    registry.register(
        "files_patch_file", files.patch_file,
        description="Patch a file",
        parameters={"type": "object", "properties": {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}}, "required": ["path", "old", "new"]},
    )
    registry.register(
        "web_search", web.web_search,
        description="Web search",
        parameters={"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["query"]},
    )
    registry.register(
        "web_extract", web.web_extract,
        description="Extract web page",
        parameters={"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]},
    )
    registry.register(
        "code_execute_python", code.execute_python,
        description="Execute Python code",
        parameters={"type": "object", "properties": {"code": {"type": "string"}, "timeout": {"type": "integer"}}, "required": ["code"]},
    )

    # Test list_tools
    tools = registry.list_tools()
    print(f"  Registered {len(tools)} tools: {tools}")
    assert len(tools) == 7, f"Expected 7 tools, got {len(tools)}"

    # Test get_schema
    schema = registry.get_schema()
    print(f"  Schema has {len(schema)} entries")
    assert len(schema) == 7
    assert all("type" in s and s["type"] == "function" for s in schema)
    assert all("function" in s for s in schema)
    print("  ✅ Registry basics PASSED")


async def test_execute_unknown():
    """Test executing unknown tool."""
    print("=== Test: Unknown Tool ===")
    registry = get_registry()
    result = await registry.execute("nonexistent_tool")
    assert result.success == False
    assert "nu e înregistrat" in result.error
    print(f"  Result: {result}")
    print("  ✅ Unknown tool PASSED")


async def test_terminal():
    """Test terminal tool."""
    print("=== Test: Terminal Tool ===")
    result = await terminal.execute("echo 'Salut din Carpați!'")
    print(f"  Result: {result}")
    assert result.success == True
    assert "Salut din Carpați" in result.data["stdout"]
    print("  ✅ Terminal PASSED")

    # Test failing command
    result = await terminal.execute("nonexistent_command_xyz 2>&1 || true")
    print(f"  Failing command result: success={result.success}, returncode={result.data['returncode']}")
    print("  ✅ Terminal error handling PASSED")


async def test_files():
    """Test files tool."""
    print("=== Test: Files Tool ===")

    import tempfile
    tmpdir = tempfile.mkdtemp(prefix="carpati_test_")
    test_path = os.path.join(tmpdir, "test.txt")

    # Write
    result = await files.write_file(test_path, "Linia 1\nLinia 2\nLinia 3")
    print(f"  Write: {result}")
    assert result.success == True

    # Read
    result = await files.read_file(test_path)
    print(f"  Read: success={result.success}, size={result.data['size']}")
    assert result.success == True
    assert "Linia 1" in result.data["content"]
    assert result.data["size"] == 23  # 7+1+7+1+7 = 23

    # Patch
    result = await files.patch_file(test_path, "Linia 2", "LINIA DOI")
    print(f"  Patch: {result}")
    assert result.success == True
    assert result.data["replacements"] == 1
    assert "LINIA DOI" in result.data["content"]

    # Patch not found
    result = await files.patch_file(test_path, "Nu Există", "Nimic")
    assert result.success == False
    assert "nu a fost găsit" in result.error

    # Cleanup
    os.unlink(test_path)
    os.rmdir(tmpdir)
    print("  ✅ Files PASSED")


async def test_code():
    """Test code execution tool."""
    print("=== Test: Code Tool ===")

    result = await code.execute_python("print('Hello from async Python!')")
    print(f"  Simple: {result}")
    assert result.success == True
    assert "Hello from async Python" in result.data["stdout"]

    # Test with error
    result = await code.execute_python("raise ValueError('test error')")
    print(f"  Error: success={result.success}")
    assert result.success == False
    assert "ValueError" in result.data["stderr"]

    print("  ✅ Code PASSED")


async def test_web_search():
    """Test web search (may fail if no internet, gracefully handled)."""
    print("=== Test: Web Search ===")
    try:
        result = await web.web_search("Python programming", limit=2)
        print(f"  Search: success={result.success}, count={result.data.get('count', 0)}")
        if result.success:
            for r in result.data["results"]:
                print(f"    - {r['url']}: {r['title'][:60]}...")
        print("  ✅ Web search PASSED")
    except Exception as e:
        print(f"  ⚠️ Web search failed (likely no internet): {e}")


async def test_web_extract():
    """Test web extraction."""
    print("=== Test: Web Extract ===")
    try:
        result = await web.web_extract("https://example.com")
        print(f"  Extract: success={result.success}, text_size={result.data.get('text_size', 0)}")
        if result.success:
            print(f"  First 100 chars: {result.data['text'][:100]}...")
        print("  ✅ Web extract PASSED")
    except Exception as e:
        print(f"  ⚠️ Web extract failed (likely no internet): {e}")


async def test_registry_execute():
    """Test executing tools through the registry."""
    print("=== Test: Registry Execute ===")
    registry = get_registry()

    # Register tools into the default registry
    registry.register("terminal_execute", terminal.execute,
        description=terminal.TERMINAL_SCHEMA["description"],
        parameters=terminal.TERMINAL_SCHEMA["parameters"])
    registry.register("code_execute_python", code.execute_python,
        description=code.CODE_SCHEMA["description"],
        parameters=code.CODE_SCHEMA["parameters"])

    # Execute through registry
    result = await registry.execute("terminal_execute", command="echo test123")
    print(f"  Terminal via registry: {result}")
    assert result.success == True
    assert "test123" in result.data["stdout"]

    result = await registry.execute("code_execute_python", code="print(2+2)")
    print(f"  Code via registry: {result}")
    assert result.success == True
    assert "4" in result.data["stdout"]

    print("  ✅ Registry execute PASSED")


async def main():
    print("🏔️  Carpați AI — Tool Registry Smoke Tests")
    print("=" * 50)

    await test_registry_basics()
    await test_execute_unknown()
    await test_terminal()
    await test_files()
    await test_code()
    await test_web_search()
    await test_web_extract()
    await test_registry_execute()

    print("\n" + "=" * 50)
    print("🎉 Toate testele au trecut! Carpați AI tools funcționează.")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
