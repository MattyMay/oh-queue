from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class HealthService:
    """Tells if the app can reach what it depends on."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def ping_database(self) -> None:
        """Check that the database answers a query.

        Raises:
            sqlalchemy.exc.DBAPIError: The database cannot be reached.
        """
        await self._db.execute(text("SELECT 1"))
