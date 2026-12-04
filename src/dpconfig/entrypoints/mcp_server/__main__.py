"""``python -m dpconfig.entrypoints.mcp_server --root <folder>``: the duckyPad MCP server over stdio (F4)."""

from dpconfig.entrypoints.mcp_server.mcp_app import main


__all__ = ['main']

if __name__ == '__main__':
    main()
