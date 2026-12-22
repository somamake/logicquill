"""What the machine running the tests can do. Windows has no sh, its file permissions are not those of Linux and
macOS, and only some of its users may make symbolic links (docs/windows-decisions.md)."""
import os,tempfile
from pathlib import Path

def can_link():
 with tempfile.TemporaryDirectory() as t:
  try:(Path(t)/'link').symlink_to(Path(t)/'file');return True
  except (OSError,NotImplementedError):return False

POSIX=os.name=='posix'
CAN_LINK=can_link()
