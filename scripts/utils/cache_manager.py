"""
缓存管理模块
- 支持 diskcache（本地文件）和 Redis
- 不同类型内容使用不同 TTL
- 减少 80% 的外部请求
"""

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Optional

import yaml

# 默认 TTL（秒）
DEFAULT_TTLS = {
    "search_results": 21600,      # 6 小时
    "article_content": 86400,     # 24 小时
    "academic_data": 172800,      # 48 小时
    "recruitment_data": 21600,    # 6 小时
    "enterprise_info": 604800,    # 7 天
}


def load_config() -> dict:
    """加载配置文件"""
    config_path = Path(__file__).parent.parent.parent / "config" / "settings.yaml"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def make_cache_key(prefix: str, **kwargs) -> str:
    """生成缓存键：prefix + 参数的 MD5"""
    raw = json.dumps(kwargs, sort_keys=True, ensure_ascii=False)
    digest = hashlib.md5(raw.encode("utf-8")).hexdigest()
    return f"{prefix}:{digest}"


class CacheManager:
    """统一缓存管理器"""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or load_config().get("cache", {})
        self.enabled = self.config.get("enabled", True)
        self.backend = self.config.get("backend", "diskcache")
        self.ttls = {**DEFAULT_TTLS, **self.config.get("ttl", {})}
        self._store = None

        if self.enabled:
            self._init_store()

    def _init_store(self):
        if self.backend == "diskcache":
            try:
                import diskcache
                cache_dir = self.config.get("directory", "./cache")
                os.makedirs(cache_dir, exist_ok=True)
                self._store = diskcache.Cache(cache_dir)
            except ImportError:
                print("[WARN] diskcache not installed, caching disabled")
                self.enabled = False
        elif self.backend == "redis":
            try:
                import redis
                redis_cfg = self.config.get("redis", {})
                self._store = redis.Redis(
                    host=redis_cfg.get("host", "localhost"),
                    port=redis_cfg.get("port", 6379),
                    db=redis_cfg.get("db", 0),
                    password=redis_cfg.get("password") or None,
                )
                self._store.ping()
            except (ImportError, Exception) as e:
                print(f"[WARN] Redis unavailable ({e}), caching disabled")
                self.enabled = False

    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        if not self.enabled or self._store is None:
            return None

        if self.backend == "diskcache":
            return self._store.get(key)
        elif self.backend == "redis":
            val = self._store.get(key)
            if val is not None:
                return json.loads(val)
        return None

    def set(self, key: str, value: Any, category: str = "search_results"):
        """设置缓存值，根据类别使用不同 TTL"""
        if not self.enabled or self._store is None:
            return

        ttl = self.ttls.get(category, 21600)

        if self.backend == "diskcache":
            self._store.set(key, value, expire=ttl)
        elif self.backend == "redis":
            self._store.setex(key, ttl, json.dumps(value, ensure_ascii=False))

    def delete(self, key: str):
        """删除缓存"""
        if not self.enabled or self._store is None:
            return
        if self.backend == "diskcache":
            self._store.delete(key)
        elif self.backend == "redis":
            self._store.delete(key)

    def clear(self):
        """清空所有缓存"""
        if not self.enabled or self._store is None:
            return
        if self.backend == "diskcache":
            self._store.clear()
        elif self.backend == "redis":
            self._store.flushdb()

    def stats(self) -> dict:
        """返回缓存统计信息"""
        if not self.enabled:
            return {"enabled": False}

        if self.backend == "diskcache":
            return {
                "enabled": True,
                "backend": "diskcache",
                "size": len(self._store) if self._store else 0,
                "volume": self._store.volume() if self._store else 0,
            }
        return {"enabled": True, "backend": self.backend}
