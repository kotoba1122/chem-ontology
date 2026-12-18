"""Create a separate demo project; never reseed or overwrite existing molecules."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from backend.core.db import get_db,load_projects,register_project
from backend.domain.reaction_workspace import import_pilot

if __name__=='__main__':
    if 'reaction-pilot' not in load_projects():
        register_project('reaction-pilot','有机反应条件检索与对比 · ORD')
    conn=get_db('reaction-pilot')
    try:
        result=import_pilot(conn)
        conn.commit()
        print(result)
        print('打开 /app/p/reaction-pilot/research')
    finally: conn.close()
