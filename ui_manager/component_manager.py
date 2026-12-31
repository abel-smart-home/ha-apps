#!/usr/bin/env python3

from __future__ import annotations

import json
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from compatibility_utils import CompatibilityError, parse_version

DEFAULT_CATALOG = Path("/components.json")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SAFE_ID_PATTERN = re.compile(r"^[a-z0-9_]+$")


@dataclass(frozen=True)
class Component:
    component_id: str
    name: str
    option: str
    component_type: str
    version: str
    url: str
    sha256: str
    install_dir: str = ""
    filename: str = ""
    resource_url: str = ""
    resource_type: str = "module"
    integration_id: str = ""
    source_folder: str = ""
    min_home_assistant: str = ""


class CatalogError(ValueError):
    pass


def log(level: str, message: str) -> None:
    print(f"[manager] {level}: {message}", flush=True)


def read_json(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise CatalogError(f"No se pudo leer {path}: {error}") from error

    if not isinstance(data, dict):
        raise CatalogError(f"{path} debe contener un objeto JSON")

    return data


def required_text(item: dict[str, Any], key: str, component_id: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(
            f"El componente {component_id!r} requiere el campo {key!r}"
        )
    return value.strip()


def validate_config_path(path_text: str, field_name: str, component_id: str) -> None:
    path = PurePosixPath(path_text)
    if not path.is_absolute() or not path_text.startswith("/config/") or ".." in path.parts or "\\" in path_text:
        raise CatalogError(
            f"{component_id}: {field_name} debe estar dentro de /config"
        )


def load_catalog(path: Path) -> tuple[str, list[Component]]:
    data = read_json(path)

    schema_version = data.get("schema_version")
    if schema_version not in {1, 2}:
        raise CatalogError("schema_version debe ser 1 o 2")

    catalog_version = data.get("catalog_version")
    if not isinstance(catalog_version, str) or not catalog_version.strip():
        raise CatalogError("catalog_version es obligatorio")

    raw_components = data.get("components")
    if not isinstance(raw_components, list) or not raw_components:
        raise CatalogError("components debe ser una lista no vacía")

    components: list[Component] = []
    seen_ids: set[str] = set()
    seen_options: set[str] = set()

    for index, raw_item in enumerate(raw_components, start=1):
        if not isinstance(raw_item, dict):
            raise CatalogError(f"components[{index}] debe ser un objeto")

        component_id = required_text(raw_item, "id", f"posición {index}")
        if not SAFE_ID_PATTERN.fullmatch(component_id):
            raise CatalogError(f"ID de componente no válido: {component_id}")
        if component_id in seen_ids:
            raise CatalogError(f"ID duplicado: {component_id}")
        seen_ids.add(component_id)

        name = required_text(raw_item, "name", component_id)
        option = required_text(raw_item, "option", component_id)
        if not SAFE_ID_PATTERN.fullmatch(option):
            raise CatalogError(f"Opción no válida para {component_id}: {option}")
        if option in seen_options:
            raise CatalogError(f"Opción duplicada en el catálogo: {option}")
        seen_options.add(option)

        component_type = required_text(raw_item, "type", component_id)
        if component_type not in {"frontend", "integration"}:
            raise CatalogError(
                f"Tipo no válido para {component_id}: {component_type}"
            )

        version = required_text(raw_item, "version", component_id)
        url = required_text(raw_item, "url", component_id)
        if not url.startswith("https://"):
            raise CatalogError(f"La URL de {component_id} debe usar HTTPS")

        sha256 = required_text(raw_item, "sha256", component_id).lower()
        if not SHA256_PATTERN.fullmatch(sha256):
            raise CatalogError(f"SHA-256 no válido para {component_id}")

        min_home_assistant_value = raw_item.get("min_home_assistant", "")
        if min_home_assistant_value is None:
            min_home_assistant = ""
        elif isinstance(min_home_assistant_value, str):
            min_home_assistant = min_home_assistant_value.strip()
        else:
            raise CatalogError(
                f"min_home_assistant no válido para {component_id}"
            )

        if min_home_assistant:
            try:
                parse_version(min_home_assistant)
            except CompatibilityError as error:
                raise CatalogError(
                    f"Versión mínima no válida para {component_id}: "
                    f"{min_home_assistant}"
                ) from error

        common = {
            "component_id": component_id,
            "name": name,
            "option": option,
            "component_type": component_type,
            "version": version,
            "url": url,
            "sha256": sha256,
            "min_home_assistant": min_home_assistant,
        }

        if component_type == "frontend":
            install_dir = required_text(raw_item, "install_dir", component_id)
            validate_config_path(install_dir, "install_dir", component_id)

            filename = required_text(raw_item, "filename", component_id)
            if Path(filename).name != filename:
                raise CatalogError(f"filename no válido para {component_id}")

            resource_url = required_text(raw_item, "resource_url", component_id)
            if not resource_url.startswith("/local/"):
                raise CatalogError(
                    f"resource_url de {component_id} debe comenzar con /local/"
                )

            resource_type = str(raw_item.get("resource_type", "module")).strip()
            if resource_type not in {"module", "css"}:
                raise CatalogError(
                    f"resource_type no válido para {component_id}: {resource_type}"
                )

            components.append(
                Component(
                    **common,
                    install_dir=install_dir,
                    filename=filename,
                    resource_url=resource_url,
                    resource_type=resource_type,
                )
            )
            continue

        integration_id = required_text(raw_item, "integration_id", component_id)
        source_folder = required_text(raw_item, "source_folder", component_id)
        if not SAFE_ID_PATTERN.fullmatch(integration_id):
            raise CatalogError(
                f"integration_id no válido para {component_id}: {integration_id}"
            )
        if not SAFE_ID_PATTERN.fullmatch(source_folder):
            raise CatalogError(
                f"source_folder no válido para {component_id}: {source_folder}"
            )

        components.append(
            Component(
                **common,
                integration_id=integration_id,
                source_folder=source_folder,
            )
        )

    return catalog_version.strip(), components


def download(url: str, destination: Path) -> bool:
    command = [
        "curl",
        "--fail",
        "--location",
        "--silent",
        "--show-error",
        "--retry",
        "3",
        "--retry-delay",
        "2",
        "--connect-timeout",
        "20",
        "--max-time",
        "300",
        "--user-agent",
        "Smart-Home-UI-Manager/0.5.0",
        url,
        "--output",
        str(destination),
    ]
    return subprocess.run(command, check=False).returncode == 0


def safe_extract_zip(archive_path: Path, destination: Path) -> None:
    destination_resolved = destination.resolve()

    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            member_path = destination / info.filename
            member_resolved = member_path.resolve()

            if not member_resolved.is_relative_to(destination_resolved):
                raise RuntimeError("El ZIP contiene una ruta insegura")

            file_mode = (info.external_attr >> 16) & 0o170000
            if file_mode == stat.S_IFLNK:
                raise RuntimeError("El ZIP contiene enlaces simbólicos no permitidos")

            if info.is_dir():
                member_path.mkdir(parents=True, exist_ok=True)
                continue

            member_path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, member_path.open("wb") as target:
                shutil.copyfileobj(source, target)


def find_integration_source(extracted_root: Path, source_folder: str) -> Path | None:
    direct_manifest = extracted_root / "manifest.json"
    if direct_manifest.is_file():
        return extracted_root

    candidates: list[Path] = []
    for path in extracted_root.rglob(source_folder):
        if not path.is_dir() or not (path / "manifest.json").is_file():
            continue
        if path.parent.name == "custom_components":
            candidates.append(path)

    if not candidates:
        return None

    return sorted(candidates, key=lambda item: item.as_posix())[0]


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "--validate-only":
        catalog_path = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_CATALOG
        catalog_version, components = load_catalog(catalog_path)
        print(
            f"Catálogo válido: {catalog_version}; componentes: {len(components)}"
        )
        return 0

    print("El mantenimiento requiere revisión y confirmación mediante Ingress.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
