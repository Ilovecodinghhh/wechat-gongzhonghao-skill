"""
代理池管理模块
- 支持住宅代理（Residential Proxies）轮换
- 类人频率控制
- 自动重试与失败代理剔除
"""

import random
import time
from typing import Dict, List, Optional


class ProxyPool:
    """代理池管理器"""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}
        self.enabled = self.config.get("enabled", False)
        self.proxies: List[str] = []
        self._failed: set = set()
        self._last_request_time: float = 0

        # 频率限制
        rate_cfg = self.config.get("rotation", {})
        self.min_interval = 12  # 最少间隔秒数（类人频率）
        self.random_delay_min = 2
        self.random_delay_max = 8

        if self.enabled:
            self._load_proxies()

    def _load_proxies(self):
        """加载代理列表"""
        pool_url = self.config.get("pool_url", "")
        username = self.config.get("username", "")
        password = self.config.get("password", "")

        if pool_url and username:
            # 构建代理 URL
            self.proxies.append(f"http://{username}:{password}@{pool_url}")

    def get_proxy(self) -> Optional[Dict[str, str]]:
        """
        获取一个可用代理
        
        Returns:
            代理字典 {"http": "...", "https": "..."} 或 None
        """
        if not self.enabled or not self.proxies:
            return None

        available = [p for p in self.proxies if p not in self._failed]
        if not available:
            # 所有代理都失败了，重置
            self._failed.clear()
            available = self.proxies

        proxy = random.choice(available)
        return {"http": proxy, "https": proxy}

    def mark_failed(self, proxy_url: str):
        """标记代理为失败"""
        self._failed.add(proxy_url)

    def wait_for_rate_limit(self):
        """
        等待以满足频率限制
        模拟类人行为，加入随机延迟
        """
        now = time.time()
        elapsed = now - self._last_request_time

        if elapsed < self.min_interval:
            sleep_time = self.min_interval - elapsed
            sleep_time += random.uniform(self.random_delay_min, self.random_delay_max)
            time.sleep(sleep_time)

        self._last_request_time = time.time()

    def get_request_kwargs(self) -> Dict:
        """
        获取 requests 库可用的代理参数
        同时处理频率限制
        
        Returns:
            可以直接传给 requests.get(**kwargs) 的字典
        """
        self.wait_for_rate_limit()

        kwargs = {}
        proxy = self.get_proxy()
        if proxy:
            kwargs["proxies"] = proxy

        return kwargs
