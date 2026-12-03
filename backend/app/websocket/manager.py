"""
Real-Time WebSocket Connection Manager
Maintains active connections partitioned by clinic and channel (Rule 2.5).
Supports dispatching broadcasts safely from both async routes and sync FastAPI threadpool handlers.
"""

import asyncio
from typing import Dict, List, Optional
from fastapi import WebSocket


class ConnectionManager:
    """Manages real-time client connections and channel broadcasting."""

    def __init__(self):
        # Maps clinic_id -> channel -> list of WebSockets
        self.active_connections: Dict[str, Dict[str, List[WebSocket]]] = {}
        self.main_loop: Optional[asyncio.AbstractEventLoop] = None

    def set_event_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Captures FastAPI main asyncio loop so synchronous handlers can broadcast safely."""
        self.main_loop = loop

    async def connect(self, websocket: WebSocket, clinic_id: str, channel: str = "tv"):
        await websocket.accept()
        if clinic_id not in self.active_connections:
            self.active_connections[clinic_id] = {}
        if channel not in self.active_connections[clinic_id]:
            self.active_connections[clinic_id][channel] = []
        self.active_connections[clinic_id][channel].append(websocket)

    def disconnect(self, websocket: WebSocket, clinic_id: str, channel: str = "tv"):
        if (
            clinic_id in self.active_connections
            and channel in self.active_connections[clinic_id]
        ):
            if websocket in self.active_connections[clinic_id][channel]:
                self.active_connections[clinic_id][channel].remove(websocket)

    async def broadcast_to_channel(self, clinic_id: str, channel: str, message: dict):
        if (
            clinic_id in self.active_connections
            and channel in self.active_connections[clinic_id]
        ):
            for connection in list(self.active_connections[clinic_id][channel]):
                try:
                    await connection.send_json(message)
                except Exception:
                    # Stale connection will be cleaned up on next ping/pong
                    pass

    async def broadcast_to_clinic(self, clinic_id: str, message: dict, target_channel: Optional[str] = None):
        """
        Broadcasts masked non-PHI queue events across all clinic channels ('tv', 'doctor',
        'reception', 'patient', 'all') or a specific channel when explicitly requested.
        """
        if clinic_id not in self.active_connections:
            return
        channels = (
            list(self.active_connections[clinic_id].keys())
            if target_channel in (None, "tv", "all")
            else [target_channel, "all"]
        )
        seen_sockets: set[int] = set()
        for ch in channels:
            for connection in list(self.active_connections[clinic_id].get(ch, [])):
                conn_id = id(connection)
                if conn_id in seen_sockets:
                    continue
                seen_sockets.add(conn_id)
                try:
                    await connection.send_json(message)
                except Exception:
                    pass


ws_manager = ConnectionManager()
