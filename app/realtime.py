from fastapi import WebSocket


class ConnectionManager:
    """One room for each lot: who is watching it right now."""

    def __init__(self) -> None:
        self.rooms: dict[int, dict[WebSocket, str]] = {}

    def connect(self, lot_id: int, websocket: WebSocket, name: str) -> None:
        self.rooms.setdefault(lot_id, {})[websocket] = name

    def disconnect(self, lot_id: int, websocket: WebSocket) -> None:
        room = self.rooms.get(lot_id, {})
        room.pop(websocket, None)
        if not room:
            self.rooms.pop(lot_id, None)

    def online(self, lot_id: int) -> int:
        return len(self.rooms.get(lot_id, {}))

    async def broadcast(self, lot_id: int, event: dict) -> None:
        for websocket in list(self.rooms.get(lot_id, {})):
            try:
                await websocket.send_json(event)
            except Exception:
                pass    # a dead connection is removed in disconnect()


manager = ConnectionManager()
