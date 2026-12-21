"""Private directory access and exclusive file creation."""
import os
import stat
from pathlib import Path


class SecureDirectory:
    """On POSIX anchor operations to a verified, non-symlink directory descriptor."""
    def __init__(self, path):
        self.path = Path(os.path.abspath(path))
        self.fd = None
        self.closed = False
        if os.name == "posix":
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            fd = os.open("/", flags)
            try:
                for part in self.path.parts[1:]:
                    try:
                        child = os.open(part, flags, dir_fd=fd)
                    except FileNotFoundError:
                        try:
                            os.mkdir(part, 0o700, dir_fd=fd)
                        except FileExistsError:
                            pass
                        child = os.open(part, flags, dir_fd=fd)
                    os.close(fd)
                    fd = child
                info = os.fstat(fd)
                if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                    raise PermissionError("Log directory must be private and owned by the current user")
                self.fd = fd
            except BaseException:
                os.close(fd)
                raise
        else:
            # Windows ACLs are a deployment responsibility; reject known links/reparse points.
            self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
            for part in (self.path, *self.path.parents):
                info = part.lstat()
                if part.is_symlink() or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
                    raise PermissionError("Linked log directories are not supported")

    def _check(self):
        if self.closed:
            raise OSError("Diagnostic directory closed")

    def create(self, name):
        self._check()
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        fd = os.open(name if self.fd is not None else self.path / name, flags, 0o600,
                     dir_fd=self.fd)
        try:
            return os.fdopen(fd, "wb", buffering=0)
        except BaseException:
            os.close(fd)
            raise

    def unlink(self, name):
        self._check()
        os.unlink(name if self.fd is not None else self.path / name, dir_fd=self.fd)

    def replace(self, old, new):
        self._check()
        if self.fd is not None:
            os.replace(old, new, src_dir_fd=self.fd, dst_dir_fd=self.fd)
        else:
            os.replace(self.path / old, self.path / new)

    def sync(self):
        self._check()
        if self.fd is not None:
            os.fsync(self.fd)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        self.closed = True


def write_all(stream, data):
    view = memoryview(data)
    while view:
        count = stream.write(view)
        if not count or count < 0 or count > len(view):
            raise OSError("Incomplete diagnostic write")
        view = view[count:]
