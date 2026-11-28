"""Settings shared by every skill's script suite, run as `pytest skills` from this root.

The suites build throwaway git repositories. Inside a git hook (lefthook's pre-push runs the
suites) git exports variables such as GIT_DIR that name the repository being pushed; a `git
init` or `git commit` in a test would inherit them and write into that repository instead of
the throwaway one. They are removed before any test runs.
"""

import os

_INHERITED = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_PREFIX",
    "GIT_CONFIG_COUNT", "GIT_TEMPLATE_DIR",
)
_INHERITED_PREFIXES = ("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")

for _name in list(os.environ):
    if _name in _INHERITED or _name.startswith(_INHERITED_PREFIXES):
        del os.environ[_name]
