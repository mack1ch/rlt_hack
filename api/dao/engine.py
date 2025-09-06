from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

engine = create_async_engine(
    "postgresql+asyncpg://username:password@postgres-postgresql.default.svc.cluster.local:5432/default",
    echo=True,
    future=True,
    pool_size=30,
    max_overflow=40,
    pool_timeout=30
)

async_session_maker = async_sessionmaker(bind=engine, expire_on_commit=False)


async def get_db():
    async with async_session_maker() as session:
        yield session
