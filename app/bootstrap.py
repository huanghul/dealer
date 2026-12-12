"""应用启动装配：加载配置、准备数据目录、初始化数据库。"""

from app.config import AppConfig
from app.db.database import DB_FILENAME, Database, DatabaseError


class AppContext:
    """运行期共享上下文，后续任务的服务层从此处取配置与连接。"""

    def __init__(self, config, db, conn):
        self.config = config
        self.db = db
        self.conn = conn

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None


def bootstrap(config_path=None):
    config = AppConfig(config_path).load()
    config.ensure_dirs()
    db = Database(config.data_dir / DB_FILENAME)
    conn = db.initialize()
    if not db.verify_integrity(conn):
        conn.close()
        raise DatabaseError("数据库完整性检查未通过，请从最近备份恢复：%s" % db.path)
    return AppContext(config, db, conn)
