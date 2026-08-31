import threading
import time
from pathlib import Path

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from backend.services.sync_service import apply_file_sync
from backend.utils import EXCLUDED_DIRECTORIES, EXCLUDED_FILES, get_logger

logger = get_logger(__name__)


# ==========================================================
# LDM PROJECT DIRECTORY
# ==========================================================

# watcher_service.py:
#
# LDM_System/
# └── backend/
#     └── services/
#         └── watcher_service.py
#
# parents[0] -> services
# parents[1] -> backend
# parents[2] -> LDM_System
#
PROJECT_DIRECTORY = Path(
    __file__
).resolve().parents[2]


class LDMFileWatcher(FileSystemEventHandler):
    """
    Watches a directory for filesystem changes.

    Features:
    - Recursive filesystem monitoring
    - Debounced synchronization
    - Prevents simultaneous sync operations
    - Handles changes occurring during synchronization
    - Ignores system files
    - Ignores excluded directories
    - Ignores the LDM application's own project directory
    """

    def __init__(
        self,
        directory_path: str,
        debounce_seconds: float = 2.0,
    ):
        super().__init__()

        # Directory being watched
        self.directory_path = str(
            Path(directory_path).resolve()
        )

        self.root_path = Path(
            self.directory_path
        )

        self.debounce_seconds = (
            debounce_seconds
        )

        # Current debounce timer
        self.timer = None

        # Protect shared state
        self.lock = threading.Lock()

        # Prevent multiple synchronizations
        # from running at the same time
        self.sync_running = False

        # Indicates that a relevant filesystem
        # change happened while synchronization
        # was running
        self.sync_pending = False

        # Used when shutting down
        self.stopping = False

    # ==========================================================
    # PATH HELPERS
    # ==========================================================

    def _is_inside_project_directory(
        self,
        path: Path,
    ) -> bool:
        """
        Return True if the path belongs to the
        LDM application's own project directory.
        """

        try:

            path.relative_to(
                PROJECT_DIRECTORY
            )

            return True

        except ValueError:

            return False

    def _is_inside_excluded_directory(
        self,
        path: Path,
    ) -> bool:
        """
        Return True if the path is inside one of
        the configured excluded directories.
        """

        for parent in path.parents:

            # Do not check above the watched root
            if parent == self.root_path:
                break

            if parent.name in EXCLUDED_DIRECTORIES:
                return True

        return False

    # ==========================================================
    # EVENT FILTER
    # ==========================================================

    def _is_relevant_event(
        self,
        event,
    ) -> bool:
        """
        Determine whether a filesystem event should
        trigger synchronization.
        """

        # ------------------------------------------------------
        # Ignore directory events
        # ------------------------------------------------------

        if event.is_directory:
            return False

        # ------------------------------------------------------
        # Resolve event path
        # ------------------------------------------------------

        event_path = Path(
            event.src_path
        ).resolve()

        # ------------------------------------------------------
        # Event must belong to watched directory
        # ------------------------------------------------------

        try:

            event_path.relative_to(
                self.root_path
            )

        except ValueError:

            return False

        # ------------------------------------------------------
        # IMPORTANT:
        #
        # Ignore the LDM application itself.
        #
        # This prevents:
        #
        # ldm.db changes
        #      ↓
        # watcher
        #      ↓
        # sync
        #      ↓
        # ldm.db changes
        #      ↓
        # watcher
        #      ↓
        # infinite loop
        # ------------------------------------------------------

        if self._is_inside_project_directory(
            event_path
        ):
            return False

        # ------------------------------------------------------
        # Ignore system files
        # ------------------------------------------------------

        if event_path.name in EXCLUDED_FILES:
            return False

        # ------------------------------------------------------
        # Ignore excluded directories
        # ------------------------------------------------------

        if self._is_inside_excluded_directory(
            event_path
        ):
            return False

        return True

    # ==========================================================
    # FILESYSTEM EVENTS
    # ==========================================================

    def on_any_event(
        self,
        event,
    ):
        """
        Called whenever watchdog detects a filesystem event.
        """

        if self.stopping:
            return

        if not self._is_relevant_event(event):
            return

        self._restart_timer()

    # ==========================================================
    # DEBOUNCE
    # ==========================================================

    def _restart_timer(self):
        """
        Restart the debounce timer.

        Every relevant filesystem event resets the timer.

        Synchronization only starts after no relevant event
        has occurred for debounce_seconds.
        """

        with self.lock:

            if self.stopping:
                return

            # --------------------------------------------------
            # Synchronization currently running
            # --------------------------------------------------

            if self.sync_running:

                self.sync_pending = True

                return

            # --------------------------------------------------
            # Cancel previous timer
            # --------------------------------------------------

            if self.timer is not None:

                self.timer.cancel()

                self.timer = None

            # --------------------------------------------------
            # Create new debounce timer
            # --------------------------------------------------

            self.timer = threading.Timer(
                self.debounce_seconds,
                self._run_sync,
            )

            self.timer.daemon = True

            self.timer.start()

    # ==========================================================
    # SYNCHRONIZATION
    # ==========================================================

    def _run_sync(self):
        """
        Run synchronization after filesystem activity
        has settled.
        """

        with self.lock:

            if self.stopping:
                return

            # Another synchronization started
            # before this timer fired.
            if self.sync_running:

                self.sync_pending = True

                return

            self.sync_running = True

            self.timer = None

        print(
            "[LDM WATCHER] "
            "Filesystem changes settled. "
            "Synchronizing..."
        )

        try:

            result = apply_file_sync(
                self.directory_path
            )

            # --------------------------------------------------
            # Log synchronization result
            # --------------------------------------------------

            logger.info(
                f"Sync complete - "
                f"New: {result['new_inserted']} | "
                f"Modified: {result['modified_updated']} | "
                f"Removed: {result['missing_removed']} | "
                f"Unchanged: {result['unchanged']}"
            )

            # --------------------------------------------------
            # Log errors if any
            # --------------------------------------------------

            if result.get("errors"):

                logger.warning(
                    f"Sync errors: {len(result['errors'])}"
                )

        except Exception as e:

            logger.error(
                f"Sync failed: {e}",
                exc_info=True
            )

        finally:

            with self.lock:

                self.sync_running = False

                pending = self.sync_pending

                self.sync_pending = False

            # --------------------------------------------------
            # Schedule another synchronization only if
            # another relevant event happened while the
            # previous synchronization was running.
            # --------------------------------------------------

            if pending and not self.stopping:

                logger.info(
                    "Changes occurred during sync. "
                    "Scheduling another synchronization..."
                )

                self._restart_timer()

    # ==========================================================
    # STOP WATCHER
    # ==========================================================

    def stop(self):
        """
        Stop the watcher and cancel pending timers.
        """

        with self.lock:

            self.stopping = True

            self.sync_pending = False

            if self.timer is not None:

                self.timer.cancel()

                self.timer = None


# ==============================================================
# START WATCHER
# ==============================================================

def start_file_watcher(
    directory_path: str,
    debounce_seconds: float = 2.0,
):
    """
    Start watching a directory recursively.

    Filesystem changes are automatically synchronized
    with the SQLite database.
    """

    directory = Path(
        directory_path
    ).resolve()

    # ----------------------------------------------------------
    # Validate directory
    # ----------------------------------------------------------

    if not directory.is_dir():

        raise FileNotFoundError(
            f"Directory does not exist: {directory}"
        )

    # ----------------------------------------------------------
    # Create event handler
    # ----------------------------------------------------------

    event_handler = LDMFileWatcher(
        str(directory),
        debounce_seconds,
    )

    # ----------------------------------------------------------
    # Create watchdog observer
    # ----------------------------------------------------------

    observer = Observer()

    observer.schedule(
        event_handler,
        str(directory),
        recursive=True,
    )

    observer.start()

    logger.info(f"Watching: {directory}")
    logger.info(f"Debounce: {debounce_seconds} seconds")
    logger.info(f"Ignoring project: {PROJECT_DIRECTORY}")

    # ----------------------------------------------------------
    # Keep watcher alive
    # ----------------------------------------------------------

    try:

        while True:

            time.sleep(1)

    except KeyboardInterrupt:

        logger.info("Stopping watcher...")

        event_handler.stop()

        observer.stop()

    except Exception as e:

        logger.error(
            f"Unexpected error in watcher: {e}",
            exc_info=True
        )

        event_handler.stop()

        observer.stop()

    finally:

        observer.join()

        logger.info("Watcher stopped.")