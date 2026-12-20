from app.database.db import init_db
from app.mcp_server.config import MCPServerConfig
from app.mcp_server.server import create_codedna_mcp_server


def main() -> None:
    config = MCPServerConfig.from_env()
    if config.mode == "direct":
        init_db()
    server = create_codedna_mcp_server(config)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
