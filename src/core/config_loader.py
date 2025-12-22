"""Configuration loader for trading system"""
from typing import Any, Dict
import yaml
from pathlib import Path


class Config:
    """Configuration manager"""
    
    def __init__(self, config_path: str):
        self.config_path = Path(config_path)
        self._config: Dict[str, Any] = {}
        self.load()
    
    def load(self) -> None:
        """Load configuration from YAML file"""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Config file not found: {self.config_path}")
        
        with open(self.config_path, 'r', encoding='utf-8') as f:
            self._config = yaml.safe_load(f)
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value by key"""
        keys = key.split('.')
        value = self._config
        
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
                if value is None:
                    return default
            else:
                return default
        
        return value
    
    @property
    def is_dry_run(self) -> bool:
        """Check if running in dry-run mode"""
        return self.get('trading.mode', 'dry_run') == 'dry_run'
    
    @property
    def upbit_access_key(self) -> str:
        """Get Upbit access key"""
        return self.get('upbit.access_key', '')
    
    @property
    def upbit_secret_key(self) -> str:
        """Get Upbit secret key"""
        return self.get('upbit.secret_key', '')


def load_config(config_path: str = "config/config.yaml") -> Dict[str, Any]:
    """Load configuration from YAML file and return as dict"""
    config = Config(config_path)
    return config._config
