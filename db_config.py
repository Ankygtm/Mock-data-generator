"""Shared Laravel-style multi-database configuration for all mock data domains."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Iterable, Optional
from urllib.parse import quote_plus, urlsplit, urlunsplit

PROJECT_ROOT = Path(__file__).resolve().parent

CONNECTION_ALIASES: dict[str, str] = {
    "pgsql": "pgsql",
    "postgres": "pgsql",
    "postgresql": "pgsql",
    "mysql": "mysql",
    "mariadb": "mysql",
    "sql": "mysql",
    "sqlite": "sqlite",
    "sqlite3": "sqlite",
    "sqlsrv": "sqlsrv",
    "mssql": "sqlsrv",
}


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def _load_env_file_stdlib(env_path: Path) -> None:
    """Parse a KEY=VALUE .env file without overwriting existing os.environ keys."""
    if not env_path.is_file():
        return
    try:
        content = env_path.read_text(encoding="utf-8")
    except OSError:
        return
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        stripped = val.strip()
        if stripped and stripped[0] not in ('"', "'") and " #" in stripped:
            stripped = stripped.split(" #", 1)[0].rstrip()
        os.environ.setdefault(key, _strip_quotes(stripped))


def load_environment(extra_env_paths: Iterable[Path] = ()) -> None:
    """Load root .env and any optional domain .env files without overriding os.environ."""
    candidates: list[Path] = [PROJECT_ROOT / ".env", *extra_env_paths]
    try:
        from dotenv import load_dotenv  # type: ignore

        for candidate in candidates:
            if candidate.is_file():
                load_dotenv(dotenv_path=candidate, override=False)
    except ImportError:
        for candidate in candidates:
            _load_env_file_stdlib(candidate)


load_environment()


def _env_first(keys: Iterable[str], default: Optional[str] = None) -> Optional[str]:
    """Return the first non-empty environment variable value among keys."""
    for key in keys:
        val = os.getenv(key)
        if val is not None and val != "":
            return val
    return default


def _env_int(keys: Iterable[str], default: int) -> int:
    val = _env_first(keys)
    if val is None:
        return default
    try:
        return int(val)
    except ValueError as exc:
        raise ValueError(f"Invalid integer value {val!r} for keys {list(keys)}") from exc


def _env_bool(keys: Iterable[str], default: bool) -> bool:
    val = _env_first(keys)
    if val is None:
        return default
    normalized = val.strip().lower()
    if normalized in ("1", "true", "yes", "on"):
        return True
    if normalized in ("0", "false", "no", "off"):
        return False
    raise ValueError(f"Invalid boolean value {val!r} for keys {list(keys)}")


def normalize_connection_name(name: Optional[str]) -> str:
    """Normalize Laravel-style connection names and aliases."""
    raw = (name or os.getenv("DB_CONNECTION") or "pgsql").strip().lower()
    if raw not in CONNECTION_ALIASES:
        supported = ", ".join(sorted(set(CONNECTION_ALIASES.values())))
        aliases = ", ".join(sorted(CONNECTION_ALIASES.keys()))
        raise ValueError(
            f"Unsupported database connection {raw!r}. "
            f"Supported connections: {supported} (aliases: {aliases})."
        )
    return CONNECTION_ALIASES[raw]


def build_database_config() -> dict[str, Any]:
    """Build Laravel-style shared DATABASE_CONFIG dictionary from environment variables."""
    return {
        "default": os.getenv("DB_CONNECTION", "pgsql"),
        "connections": {
            "pgsql": {
                "driver": "postgresql+psycopg2",
                "url": _env_first(["PGSQL_URL", "DATABASE_URL"]),
                "host": _env_first(["PGSQL_HOST", "DB_HOST"], "127.0.0.1"),
                "port": _env_int(["PGSQL_PORT", "DB_PORT"], 5432),
                "database": _env_first(["PGSQL_DATABASE", "DB_DATABASE"], "mock_data_demo"),
                "username": _env_first(["PGSQL_USERNAME", "DB_USERNAME"], "postgres"),
                "password": _env_first(["PGSQL_PASSWORD", "DB_PASSWORD"], ""),
                "schema": _env_first(["PGSQL_SCHEMA", "DB_SCHEMA"], "public"),
                "sslmode": _env_first(["PGSQL_SSLMODE", "DB_SSLMODE"], "prefer"),
            },
            "mysql": {
                "driver": "mysql+pymysql",
                "url": _env_first(["MYSQL_URL", "DATABASE_URL"]),
                "host": _env_first(["MYSQL_HOST", "DB_HOST"], "127.0.0.1"),
                "port": _env_int(["MYSQL_PORT", "DB_PORT"], 3306),
                "database": _env_first(["MYSQL_DATABASE", "DB_DATABASE"], "mock_data_demo"),
                "username": _env_first(["MYSQL_USERNAME", "DB_USERNAME"], "root"),
                "password": _env_first(["MYSQL_PASSWORD", "DB_PASSWORD"], ""),
                "charset": _env_first(["MYSQL_CHARSET", "DB_CHARSET"], "utf8mb4"),
            },
            "sqlite": {
                "driver": "sqlite",
                "url": _env_first(["SQLITE_URL"]),
                "database": _env_first(
                    ["SQLITE_DATABASE"],
                    str(PROJECT_ROOT / "mock_data_demo.db"),
                ),
            },
            "sqlsrv": {
                "driver": "mssql+pyodbc",
                "url": _env_first(["SQLSRV_URL", "DATABASE_URL"]),
                "host": _env_first(["SQLSRV_HOST", "DB_HOST"], "127.0.0.1"),
                "port": _env_int(["SQLSRV_PORT", "DB_PORT"], 1433),
                "database": _env_first(["SQLSRV_DATABASE", "DB_DATABASE"], "mock_data_demo"),
                "username": _env_first(["SQLSRV_USERNAME", "DB_USERNAME"], "sa"),
                "password": _env_first(["SQLSRV_PASSWORD", "DB_PASSWORD"], ""),
                "odbc_driver": _env_first(["SQLSRV_ODBC_DRIVER"], "ODBC Driver 18 for SQL Server"),
                "trust_server_certificate": _env_first(["SQLSRV_TRUST_SERVER_CERTIFICATE"], "yes"),
            },
        },
    }


DATABASE_CONFIG: dict[str, Any] = build_database_config()


def reload_database_config() -> dict[str, Any]:
    """Refresh DATABASE_CONFIG from the current environment variables."""
    global DATABASE_CONFIG
    DATABASE_CONFIG = build_database_config()
    return DATABASE_CONFIG


def _resolve_sqlite_database(database: str) -> str:
    """Resolve a SQLite database name or path consistently."""
    if database == ":memory:":
        return ":memory:"
    has_sep = ("/" in database) or ("\\" in database)
    if has_sep:
        return database
    filename = (
        database
        if database.endswith((".db", ".sqlite", ".sqlite3"))
        else f"{database}.db"
    )
    return str(PROJECT_ROOT / filename)


def get_connection_config(
    connection_name: Optional[str] = None,
    database: Optional[str] = None,
) -> dict[str, Any]:
    """Return connection config for the chosen connection, optionally overriding database name."""
    target = normalize_connection_name(connection_name or DATABASE_CONFIG.get("default"))
    connections = DATABASE_CONFIG.get("connections", {})
    if target not in connections:
        raise KeyError(f"Connection {target!r} is missing from DATABASE_CONFIG['connections'].")
    cfg = dict(connections[target])
    cfg["name"] = target
    if database is not None and database.strip():
        clean_db = database.strip()
        cfg["database"] = _resolve_sqlite_database(clean_db) if target == "sqlite" else clean_db
    return cfg


def _override_url_database(explicit_url: str, conn_name: str, database: str) -> str:
    """Replace the database segment in an explicit connection URL."""
    if conn_name == "sqlite":
        if database == ":memory:":
            return "sqlite:///:memory:"
        resolved = Path(database).expanduser().resolve()
        return f"sqlite:///{resolved.as_posix()}"

    try:
        from sqlalchemy.engine import make_url  # type: ignore

        url_obj = make_url(explicit_url).set(database=database)
        return url_obj.render_as_string(hide_password=False)
    except ImportError:
        parsed = urlsplit(explicit_url)
        new_path = f"/{quote_plus(database)}"
        return urlunsplit((parsed.scheme, parsed.netloc, new_path, parsed.query, parsed.fragment))


def _build_url_fallback(cfg: dict[str, Any]) -> str:
    """Pure-stdlib SQLAlchemy URL builder when SQLAlchemy is not installed."""
    conn_name = cfg["name"]
    driver = cfg["driver"]
    if conn_name == "sqlite":
        db_path = str(cfg["database"])
        if db_path == ":memory:":
            return "sqlite:///:memory:"
        resolved = Path(db_path).expanduser().resolve()
        return f"sqlite:///{resolved.as_posix()}"

    user = quote_plus(str(cfg.get("username") or ""))
    password = cfg.get("password")
    auth = f"{user}:{quote_plus(str(password))}" if password not in (None, "") else user
    host = cfg.get("host") or "127.0.0.1"
    port = cfg.get("port")
    host_part = f"{host}:{port}" if port else str(host)
    database = quote_plus(str(cfg.get("database") or ""))

    query_items: list[str] = []
    if conn_name == "pgsql" and cfg.get("sslmode"):
        query_items.append(f"sslmode={quote_plus(str(cfg['sslmode']))}")
    elif conn_name == "mysql" and cfg.get("charset"):
        query_items.append(f"charset={quote_plus(str(cfg['charset']))}")
    elif conn_name == "sqlsrv":
        if cfg.get("odbc_driver"):
            query_items.append(f"driver={quote_plus(str(cfg['odbc_driver']))}")
        if cfg.get("trust_server_certificate"):
            query_items.append(
                f"TrustServerCertificate={quote_plus(str(cfg['trust_server_certificate']))}"
            )

    query_str = f"?{'&'.join(query_items)}" if query_items else ""
    return f"{driver}://{auth}@{host_part}/{database}{query_str}"


def build_database_url(
    connection_name: Optional[str] = None,
    database: Optional[str] = None,
) -> str:
    """Build a SQLAlchemy-compatible database URL using shared credentials and optional DB name."""
    cfg = get_connection_config(connection_name, database=database)
    conn_name = cfg["name"]
    explicit_url = cfg.get("url")
    if explicit_url:
        url_str = str(explicit_url)
        if database is not None and database.strip():
            return _override_url_database(url_str, conn_name, str(cfg["database"]))
        return url_str

    if conn_name == "sqlite":
        db_path = str(cfg["database"])
        if db_path == ":memory:":
            return "sqlite:///:memory:"
        resolved = Path(db_path).expanduser().resolve()
        return f"sqlite:///{resolved.as_posix()}"

    try:
        from sqlalchemy.engine import URL  # type: ignore

        query: dict[str, str] = {}
        if conn_name == "pgsql" and cfg.get("sslmode"):
            query["sslmode"] = str(cfg["sslmode"])
        elif conn_name == "mysql" and cfg.get("charset"):
            query["charset"] = str(cfg["charset"])
        elif conn_name == "sqlsrv":
            if cfg.get("odbc_driver"):
                query["driver"] = str(cfg["odbc_driver"])
            if cfg.get("trust_server_certificate"):
                query["TrustServerCertificate"] = str(cfg["trust_server_certificate"])

        url_obj = URL.create(
            drivername=str(cfg["driver"]),
            username=cfg.get("username") or None,
            password=cfg.get("password") or None,
            host=cfg.get("host") or "127.0.0.1",
            port=int(cfg["port"]) if cfg.get("port") else None,
            database=str(cfg.get("database") or ""),
            query=query,
        )
        return url_obj.render_as_string(hide_password=False)
    except ImportError:
        return _build_url_fallback(cfg)


def mask_database_url(url: str) -> str:
    """Mask password in a database URL for safe terminal/log output."""
    if url.startswith("sqlite:"):
        return url
    try:
        parsed = urlsplit(url)
        if parsed.password is None:
            return url
        username = parsed.username or ""
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        netloc = f"{username}:***@{host}{port}"
        return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))
    except Exception:
        return "<masked-database-url>"
