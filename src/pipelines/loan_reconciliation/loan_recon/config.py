from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Each field can be overridden by the environment variable of the same name."""

    warehouse_dir: Path = Path("data/warehouse")
    recon_output_dir: Path = Path("output")
    recon_log_level: str = "INFO"
