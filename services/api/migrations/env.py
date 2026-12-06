from alembic import context
from grove.db import Base, engine


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


external = context.config.attributes.get("connection")
if external is not None:
    migrate(external)
else:
    with engine.begin() as connection:
        migrate(connection)
