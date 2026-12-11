import os

os.environ.setdefault("COINNODEOS_NO_UPDATE_CHECK", "1")
os.environ.setdefault("COINNODEOS_NO_MOUNT", "1")
# Tests dürfen nie in die echten Systemordner schreiben
import tempfile  # noqa: E402

os.environ.setdefault("COINNODEOS_RUN", tempfile.mkdtemp(prefix="cnos-run-"))
