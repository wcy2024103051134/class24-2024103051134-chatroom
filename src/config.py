"""全局配置：所有可调参数集中在此，便于报告中的参数对照。"""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_dotenv():
    """极简 .env 读取，避免额外依赖 python-dotenv。"""
    path = os.path.join(BASE_DIR, ".env")
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()

# ---------- MySQL：权威持久层 ----------
MYSQL = {
    "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
    "port": int(os.getenv("MYSQL_PORT", "3306")),
    "user": os.getenv("MYSQL_USER", "root"),
    "password": os.getenv("MYSQL_PASSWORD", ""),
    "database": os.getenv("MYSQL_DB", "chatroom"),
    "charset": "utf8mb4",
    "autocommit": False,
    "connect_timeout": 3,
}

# ---------- Redis：实时状态层 ----------
REDIS = {
    "host": os.getenv("REDIS_HOST", "127.0.0.1"),
    "port": int(os.getenv("REDIS_PORT", "6379")),
    "db": int(os.getenv("REDIS_DB", "0")),
    "decode_responses": True,
    "protocol": 2,                 # 服务端为 Redis 5.0，显式使用 RESP2
    "socket_connect_timeout": 2,
}

# ---------- 业务参数（与指导书一一对应） ----------
NICK_MAX_LEN = 32          # F1：昵称 1~32 位
SESSION_TTL = 30 * 60      # F2：30 分钟无操作重新登录
PAGE_SIZE = 20             # F3/F6：首屏与翻页均为 20 条
HEAT_WINDOW = 200          # F7：热窗口最多 200 条
MSG_MAX_LEN = 500          # F4：单条不超过 500 字
RATE_WINDOW = 120          # F4：120 秒内重复内容拒绝
ONLINE_TIMEOUT = 10 * 60   # F5：10 分钟无活动视为离线

# ---------- key 前缀（统一登记在 docs/key-registry.md） ----------
PREFIX = "chat"
K_NICK_POOL = f"{PREFIX}:nick:pool"        # Set     昵称原子去重
K_TOKEN = f"{PREFIX}:token:"               # String  会话令牌
K_HOT = f"{PREFIX}:hot:messages"           # List    热消息窗口
K_ONLINE = f"{PREFIX}:online:set"          # Set     在线集合
K_ACTIVE = f"{PREFIX}:active:hash"         # Hash    昵称 -> 最近活跃时间
K_RATE = f"{PREFIX}:rate:"                 # String  刷屏限制标记
K_SEQ = f"{PREFIX}:msgseq:"                # String  昵称内消息序号
K_QUEUE = f"{PREFIX}:archive:queue"        # List    待归档队列
K_DOWN = f"{PREFIX}:mysql:down"            # String  MySQL 降级标记