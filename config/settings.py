"""
配置管理
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """应用配置"""
    
    # 应用信息
    APP_NAME: str = "Fund Data Sync"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    
    # 服务配置
    HOST: str = "0.0.0.0"
    PORT: int = 3390
    
    # 数据库配置
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "fundwise"
    DB_PASSWORD: str = "password123"
    DB_NAME: str = "fundwise_backtest"
    
    @property
    def DATABASE_URL(self) -> str:
        return f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
    
    @property
    def ASYNC_DATABASE_URL(self) -> str:
        return f"mysql+aiomysql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
    
    # 数据源配置
    TIANTIAN_BASE_URL: str = "http://api.fund.eastmoney.com"
    TIANTIAN_RATE_LIMIT: float = 0.3  # 请求间隔(秒)
    
    # 校验规则配置
    MAX_DAILY_RETURN_WARNING: float = 0.10  # 日收益率预警阈值
    MAX_DAILY_RETURN_FATAL: float = 0.20    # 日收益率致命阈值
    MAX_MISSING_RATIO: float = 0.05         # 最大缺失率
    MAX_SOURCE_DIFF_RATIO: float = 0.001    # 多源差异阈值
    
    # 定时任务配置
    SCHEDULER_ENABLED: bool = True
    DAILY_UPDATE_TIME: str = "18:00"  # 每日更新时间
    BACKFILL_TIME: str = "02:00"      # 历史回补时间
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()


settings = get_settings()