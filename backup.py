# -*- coding: utf-8 -*-
"""数据库备份：python backup.py [目标目录]
使用 SQLite 在线备份 API（服务运行中也可安全执行），
备份到 ./backups/chem_ontology_YYYYMMDD_HHMMSS.db，默认保留最近 30 份。
"""
import os
import sys
import glob
import sqlite3
import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# 默认备份 default 项目库；可用环境变量 BACKUP_PROJECT 指定其他项目 id
DB_PATH = os.path.join(BASE_DIR, 'data', 'proj_%s.db' % os.environ.get('BACKUP_PROJECT', 'default'))
KEEP = 30


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE_DIR, 'backups')
    os.makedirs(out_dir, exist_ok=True)
    if not os.path.exists(DB_PATH):
        print('[备份] 数据库不存在：%s' % DB_PATH)
        return 1
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    dst = os.path.join(out_dir, 'chem_ontology_%s.db' % stamp)

    src = sqlite3.connect(DB_PATH)
    tgt = sqlite3.connect(dst)
    src.backup(tgt)  # 在线备份，运行中的服务不受影响
    tgt.close()
    src.close()
    print('[备份] %s (%.1f KB)' % (dst, os.path.getsize(dst) / 1024))

    olds = sorted(glob.glob(os.path.join(out_dir, 'chem_ontology_*.db')))[:-KEEP]
    for f in olds:
        os.remove(f)
        print('[清理] 删除过期备份 %s' % f)
    return 0


if __name__ == '__main__':
    sys.exit(main())
