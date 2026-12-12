from mcp.server.fastmcp import FastMCP

server = FastMCP("test")
@server.tool()
def fl_ping() -> dict:
    return {"status": "READY"}


@server.tool()
def fl_set_tempo(bpm: int) -> str:
    assert bpm == 95
    return "tempo ok"

@server.tool()
def fl_write_piano_roll_notes(notes: list[dict], mode: str) -> str:
    assert mode == "append" and len(notes) == 18
    return "notes ok"

if __name__ == "__main__":
    server.run()
