"""
Shared database connection utilities
Consolidates HANA connection management to avoid code duplication
"""

import os
import logging
import hdbcli.dbapi as hana_db
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)

# Global connection instances
_db_connection = None
_hana_ml_connection = None

# Configuration from environment variables
HANA_HOST = os.getenv("HANA_HOST")
HANA_PORT = int(os.getenv("HANA_PORT", "443"))
HANA_USER = os.getenv("HANA_USER")
HANA_PASSWORD = os.getenv("HANA_PASSWORD")
HANA_DATABASE = os.getenv("HANA_DATABASE")
HANA_ENCRYPT = os.getenv("HANA_ENCRYPT", "true").lower() == "true"


def get_hana_connection(use_global: bool = False):
    """
    Get or create HANA database connection with retry logic.

    Args:
        use_global: If True, reuse global connection. If False, create new connection.
                   Use False for scripts, True for long-running servers.

    Returns:
        HANA database connection or None if connection fails
    """
    global _db_connection

    # For non-global usage, always create new connection
    if not use_global:
        if not all([HANA_HOST, HANA_USER, HANA_PASSWORD]):
            logger.warning("HANA connection parameters not fully configured")
            return None

        try:
            logger.info(f"Creating new HANA connection to {HANA_HOST}:{HANA_PORT}")
            return hana_db.connect(
                address=HANA_HOST,
                port=HANA_PORT,
                user=HANA_USER,
                password=HANA_PASSWORD,
                database=HANA_DATABASE,
                encrypt=HANA_ENCRYPT
            )
        except Exception as e:
            logger.error(f"Failed to connect to HANA Cloud: {e}")
            return None

    # Global connection logic (for server use)
    if _db_connection is None:
        if not all([HANA_HOST, HANA_USER, HANA_PASSWORD]):
            logger.warning("HANA connection parameters not fully configured")
            return None

        try:
            logger.info(f"Attempting to connect to HANA Cloud at {HANA_HOST}:{HANA_PORT}")
            _db_connection = hana_db.connect(
                address=HANA_HOST,
                port=HANA_PORT,
                user=HANA_USER,
                password=HANA_PASSWORD,
                database=HANA_DATABASE,
                encrypt=HANA_ENCRYPT
            )
            logger.info("Successfully connected to HANA Cloud database")
        except Exception as e:
            logger.error(f"Failed to connect to HANA Cloud: {e}")
            _db_connection = None
            return None

    # Test if connection is still alive
    try:
        if _db_connection:
            cursor = _db_connection.cursor()
            cursor.execute("SELECT 1 FROM DUMMY")
            cursor.fetchone()
            cursor.close()
            return _db_connection
    except Exception as e:
        logger.warning(f"Connection test failed, reconnecting: {e}")
        _db_connection = None
        return get_hana_connection(use_global=True)

    return _db_connection


def get_hana_ml_connection(use_global: bool = True):
    """
    Get or create HANA ML ConnectionContext for model operations.

    Args:
        use_global: If True, reuse global connection. If False, create new connection.

    Returns:
        HANA ML ConnectionContext or None if connection fails
    """
    global _hana_ml_connection

    try:
        from hana_ml.dataframe import ConnectionContext
    except ImportError:
        logger.warning("hana-ml package not available")
        return None

    # For non-global usage, always create new connection
    if not use_global:
        if not all([HANA_HOST, HANA_USER, HANA_PASSWORD]):
            logger.warning("HANA ML connection parameters not configured")
            return None

        try:
            logger.info("Creating new HANA ML ConnectionContext")
            return ConnectionContext(
                address=HANA_HOST,
                port=HANA_PORT,
                user=HANA_USER,
                password=HANA_PASSWORD,
                encrypt=HANA_ENCRYPT,
                sslValidateCertificate=False
            )
        except Exception as e:
            logger.error(f"Failed to create HANA ML connection: {e}")
            return None

    # Global connection logic
    if _hana_ml_connection is None:
        if not all([HANA_HOST, HANA_USER, HANA_PASSWORD]):
            logger.warning("HANA ML connection parameters not configured")
            return None

        try:
            logger.info("Creating global HANA ML ConnectionContext")
            _hana_ml_connection = ConnectionContext(
                address=HANA_HOST,
                port=HANA_PORT,
                user=HANA_USER,
                password=HANA_PASSWORD,
                encrypt=HANA_ENCRYPT,
                sslValidateCertificate=False
            )
            logger.info("HANA ML connection established")

        except Exception as e:
            logger.error(f"Failed to create HANA ML connection: {e}")
            _hana_ml_connection = None
            return None

    return _hana_ml_connection
