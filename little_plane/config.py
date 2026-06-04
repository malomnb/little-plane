import os
from dataclasses import dataclass, field
from typing import Optional

import yaml

DEFAULT_CONFIG_PATHS = [
    "./config.yaml",
    os.path.expanduser("~/.little-plane.yaml"),
]


@dataclass
class ServerConfig:
    protocol: str = "imap"
    host: str = ""
    port: int = 993
    ssl: bool = True
    username: str = ""
    password: str = ""


@dataclass
class Config:
    server: ServerConfig = field(default_factory=ServerConfig)


def load_config(path: Optional[str] = None) -> Config:
    if path is None:
        for candidate in DEFAULT_CONFIG_PATHS:
            if os.path.exists(candidate):
                path = candidate
                break

    if path is None:
        raise FileNotFoundError(
            "No config file found. Create config.yaml or ~/.little-plane.yaml\n"
            "See config.example.yaml for reference."
        )

    with open(path) as f:
        data = yaml.safe_load(f)

    server_data = data.get("server", {})
    protocol = server_data.get("protocol", "imap").lower()

    if protocol not in ("imap", "pop3"):
        raise ValueError(f"Unsupported protocol '{protocol}'. Use 'imap' or 'pop3'.")

    host = server_data.get("host", "")
    if not host:
        raise ValueError("server.host is required in config.")

    username = server_data.get("username", "")
    if not username:
        raise ValueError("server.username is required in config.")

    default_port = 993 if protocol == "imap" else 995
    server = ServerConfig(
        protocol=protocol,
        host=host,
        port=server_data.get("port", default_port),
        ssl=server_data.get("ssl", True),
        username=username,
        password=server_data.get("password", ""),
    )

    return Config(server=server)
