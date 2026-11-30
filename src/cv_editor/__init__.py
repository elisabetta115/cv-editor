"""The CV editor's code, one module per job (see the README, "For developers")."""
import sys

__version__ = "1.0.0"   # the version of the app (packaging/): a release on GitHub is called v + this

if sys.version_info < (3, 11):
    sys.exit("Python 3.11 or newer is required.")
