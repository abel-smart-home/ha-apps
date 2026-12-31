#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import sys
from typing import Any

import websocket


WEBSOCKET_URL = "ws://supervisor/core/websocket"


def log(message: str) -> None:
    print(f"[resource] {message}", flush=True)


def fail(message: str) -> int:
    print(f"[resource] ERROR: {message}", file=sys.stderr, flush=True)
    return 1


def receive_json(connection: websocket.WebSocket) -> dict[str, Any]:
    raw_message = connection.recv()
    if isinstance(raw_message, bytes):
        raw_message = raw_message.decode("utf-8")

    message = json.loads(raw_message)

    if not isinstance(message, dict):
        raise ValueError("Home Assistant devolvió una respuesta no válida")

    return message


def wait_for_response(
    connection: websocket.WebSocket,
    request_id: int,
) -> dict[str, Any]:
    while True:
        message = receive_json(connection)

        if message.get("id") == request_id:
            return message


def list_resources(
    connection: websocket.WebSocket,
    request_id: int,
) -> list[dict[str, Any]]:
    connection.send(
        json.dumps(
            {
                "id": request_id,
                "type": "lovelace/resources",
            }
        )
    )

    response = wait_for_response(connection, request_id)
    if not response.get("success"):
        error = response.get("error", {})
        raise RuntimeError(
            error.get("message", "No se pudieron consultar los recursos")
        )

    resources = response.get("result")

    if not isinstance(resources, list):
        raise RuntimeError("La lista de recursos no tiene el formato esperado")

    return [
        resource
        for resource in resources
        if isinstance(resource, dict)
    ]


def matching_resources(
    resources: list[dict[str, Any]],
    base_url: str,
) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []

    for resource in resources:
        resource_url = str(resource.get("url", ""))
        resource_base_url = resource_url.split("?", maxsplit=1)[0]

        if resource_base_url == base_url:
            matches.append(resource)

    return matches


def normalized(resources):
    return sorted(({"id": str(r.get("id", "")), "url": str(r.get("url", "")),
                    "type": str(r.get("type", r.get("res_type", "")))} for r in resources),
                  key=lambda r: (r["id"], r["url"], r["type"]))


def connect():
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise RuntimeError("Token de Supervisor no disponible")
    connection = websocket.create_connection(WEBSOCKET_URL, timeout=10, suppress_origin=True)
    try:
        if receive_json(connection).get("type") != "auth_required":
            raise RuntimeError("Autenticación no disponible")
        connection.send(json.dumps({"type": "auth", "access_token": token}))
        if receive_json(connection).get("type") != "auth_ok":
            raise RuntimeError("Core rechazó la autenticación")
        return connection
    except Exception:
        connection.close()
        raise


def current(base_url):
    connection = connect()
    try:
        return normalized(matching_resources(list_resources(connection, 1), base_url))
    finally:
        connection.close()


def corresponds(observed, desired):
    if len(observed) != len(desired):
        return False
    if not desired:
        return True
    if len(desired) != 1:
        return observed == desired
    actual, target = observed[0], desired[0]
    return (actual["url"] == target["url"] and actual["type"] == target["type"]
            and bool(actual["id"]) and (not target.get("id") or actual["id"] == target["id"]))


def change_verified(base_url, expected, desired):
    """A single approved effect; query again even on lost response."""
    connection = connect()
    try:
        observed = normalized(matching_resources(list_resources(connection, 1), base_url))
        if corresponds(observed, desired):
            return observed
        if observed != expected or len(observed) > 1 or len(desired) > 1 or (observed and not observed[0]["id"]):
            raise ValueError("Conflicto en recursos de Lovelace")
        if not desired:
            request = {"id": 2, "type": "lovelace/resources/delete", "resource_id": observed[0]["id"]}
        else:
            request = {"id": 2, "type": "lovelace/resources/update" if observed else "lovelace/resources/create",
                       "url": desired[0]["url"], "res_type": desired[0]["type"]}
            if observed:
                request["resource_id"] = observed[0]["id"]
        try:
            connection.send(json.dumps(request))
            wait_for_response(connection, 2)
        except (OSError, ValueError, RuntimeError, websocket.WebSocketException):
            pass  # The effect may have been accepted before the connection failed.
    finally:
        connection.close()
    observed = current(base_url)
    if not corresponds(observed, desired):
        raise ValueError("Resultado del recurso no confirmado; consulta antes de repetir")
    return observed


def main() -> int:
    return fail("Los cambios de recursos requieren una operación confirmada en Ingress.")


if __name__ == "__main__":
    raise SystemExit(main())
