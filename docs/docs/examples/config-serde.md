# Configuration Serde

A common use case is to describe the configuration for an application as dataclasses, then deserialize it from a
JSON, YAML or TOML file.

```py
from __future__ import annotations
import databind.json
import dataclasses
import tomllib
from pathlib import Path

@dataclasses.dataclass
class ServerConfig:
    host: str
    port: int = 8080

@dataclasses.dataclass
class MainConfig:
    server: ServerConfig

    @staticmethod
    def load_toml(path: Path | str) -> MainConfig:
        data = tomllib.loads(Path(path).read_text())
        return databind.json.load(data, MainConfig, filename=str(path))

config = MainConfig.load_toml("config.toml")
```

An example config TOML file that can be parsed with the above configuration:

```toml
[server]
host = "localhost"
port = 8080
```

Note that any extra keys that are not expected per the schema will raise a `databind.core.converter.ConversionError`.

!!! danger Runtime type introspection

    Databind uses Python runtime type annotation introspection using the [`typeapi`][typeapi] package. This requires
    that all type annotations that databind comes in contact with must be valid expressions in the current Python
    version, even if `from __future__ import annotations` is used.

[typeapi]: https://pypi.org/project/typeapi/
