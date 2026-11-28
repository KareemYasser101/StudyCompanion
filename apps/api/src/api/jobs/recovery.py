import logging

logger = logging.getLogger(__name__)


async def recover_unfinished_jobs() -> None:
    """Re-run jobs a restart interrupted (called once on API startup).

    P1: re-schedule materials left in a non-final status; P5: reset imports left "running".
    """
    logger.info("Background job recovery: nothing to recover yet (P1/P5).")
