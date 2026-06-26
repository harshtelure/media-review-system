"""Drop every table and recreate from the current models. I use this when
I change the schema or want a clean slate. Redis caches are not touched; run
seeder.rebuild_cache if you want to repopulate top-rated."""
from config.db import engine, Base, init_db

from models.user import User  
from models.media import Media
from models.review import Review  
from models.favorite import Favorite  


def reset():
    print("Dropping all tables...")
    Base.metadata.drop_all(engine)
    print("Recreating tables...")
    init_db()
    print("Database reset complete. All data has been removed.")


if __name__ == "__main__":
    reset()
