"""Filesystem primitives for the operation journal and its owned objects."""
from __future__ import annotations

import ctypes
import errno
import hashlib
import os
import platform
import stat
import uuid
from contextlib import contextmanager
from pathlib import Path


LINUX = os.name == "posix"
NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
DIRECTORY = getattr(os, "O_DIRECTORY", 0)


def identity(info):
    return info.st_dev, info.st_ino, stat.S_IFMT(info.st_mode)


@contextmanager
def parent_fd(path):
    """Walk absolute parent components without following links on HAOS."""
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts or path == path.parent:
        raise ValueError("Ruta de archivo inválida")
    if not LINUX:
        for parent in path.parents:
            if parent.is_symlink():
                raise ValueError(f"Enlace simbólico: {parent}")
        yield None
        return
    fd = os.open(path.anchor, os.O_RDONLY | DIRECTORY | NOFOLLOW)
    try:
        for part in path.parent.parts[1:]:
            next_fd = os.open(part, os.O_RDONLY | DIRECTORY | NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        yield fd
        if identity(os.fstat(fd)) != identity(path.parent.lstat()):
            raise ValueError(f"La carpeta padre cambió: {path.parent}")
    finally:
        os.close(fd)


def sync_directory(path):
    if LINUX:
        with parent_fd(Path(path) / ".sync") as fd:
            os.fsync(fd)


def _hash_fd(fd, before):
    digest = hashlib.sha256()
    while chunk := os.read(fd, 1024 * 1024):
        digest.update(chunk)
    after = os.fstat(fd)
    if (identity(before), before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            identity(after), after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        raise ValueError("Archivo modificado durante la lectura")
    return digest.hexdigest()


def _entry(path, relative, entries, parent=None):
    name = path.name if parent is not None else path
    before = os.stat(name, dir_fd=parent, follow_symlinks=False)
    mode = stat.S_IMODE(before.st_mode)
    if stat.S_ISDIR(before.st_mode):
        entries.append([relative, "dir", 0, "", mode])
        if LINUX:
            fd = os.open(name, os.O_RDONLY | DIRECTORY | NOFOLLOW, dir_fd=parent)
            try:
                if identity(os.fstat(fd)) != identity(before):
                    raise ValueError("Directorio reemplazado durante la lectura")
                children = sorted(os.listdir(fd))
                for child in children:
                    rel = child if relative == "." else relative + "/" + child
                    _entry(path / child, rel, entries, fd)
                if sorted(os.listdir(fd)) != children:
                    raise ValueError("Directorio modificado durante la lectura")
            finally:
                os.close(fd)
        else:
            for child in sorted(path.iterdir()):
                rel = child.name if relative == "." else relative + "/" + child.name
                _entry(child, rel, entries)
    elif stat.S_ISREG(before.st_mode) and before.st_nlink == 1:
        fd = os.open(name, os.O_RDONLY | NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=parent)
        try:
            opened = os.fstat(fd)
            if identity(opened) != identity(before) or opened.st_nlink != 1:
                raise ValueError("Archivo reemplazado durante la lectura")
            entries.append([relative, "file", opened.st_size, _hash_fd(fd, opened), mode])
        finally:
            os.close(fd)
    else:
        raise ValueError(f"Enlace o archivo especial no permitido: {path}")
    if identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity(before):
        raise ValueError(f"Objeto reemplazado durante la lectura: {path}")


def snapshot(path):
    path = Path(path)
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    entries = []
    with parent_fd(path) as fd:
        _entry(path, ".", entries, fd)
    return sorted(entries)


def mkdir(path, mode=0o755):
    with parent_fd(path) as fd:
        os.mkdir(path.name if fd is not None else path, mode, dir_fd=fd)
        if fd is not None:
            child = os.open(path.name, os.O_RDONLY | DIRECTORY | NOFOLLOW, dir_fd=fd)
            try:
                os.fchmod(child, mode)
                os.fsync(child)
            finally:
                os.close(child)
            os.fsync(fd)


def ensure_directory(path):
    if path.is_dir() and not path.is_symlink():
        with parent_fd(path / ".check"):
            pass
        return
    if os.path.lexists(path):
        raise ValueError(f"Directorio inválido: {path}")
    ensure_directory(path.parent)
    mkdir(path)


def rename_exclusive(source, target):
    """Publish a name without ever replacing an existing destination."""
    source, target = Path(source), Path(target)
    with parent_fd(source) as first, parent_fd(target) as second:
        if not LINUX:
            os.rename(source, target)  # Windows rename rejects an existing target.
            return
        libc = ctypes.CDLL(None, use_errno=True)
        rename = getattr(libc, "renameat2", None)
        arguments = (ctypes.c_int(first), ctypes.c_char_p(os.fsencode(source.name)),
                     ctypes.c_int(second), ctypes.c_char_p(os.fsencode(target.name)), ctypes.c_uint(1))
        if rename is None:
            number = {"x86_64": 316, "aarch64": 276}.get(platform.machine())
            if number is None:
                raise OSError(errno.ENOSYS, "Rename exclusivo no disponible")
            result = libc.syscall(ctypes.c_long(number), *arguments)
        else:
            result = rename(*arguments)
        if result != 0:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), str(target))
        os.fsync(first)
        os.fsync(second)


def write_atomic(path, data, replace=False, mode=0o600):
    """Flush a temporary file, publish and flush the parent (errors are significant)."""
    ensure_directory(path.parent)
    staging = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with parent_fd(staging) as fd:
        name = staging.name if fd is not None else staging
        out = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, mode, dir_fd=fd)
        with os.fdopen(out, "wb") as stream:
            if LINUX:
                os.fchmod(stream.fileno(), mode)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(name, path.name if fd is not None else path, src_dir_fd=fd, dst_dir_fd=fd)
            if fd is not None:
                os.fsync(fd)
        else:
            rename_exclusive(staging, path)


def read_file(path, maximum):
    with parent_fd(path) as fd:
        name = path.name if fd is not None else path
        source = os.open(name, os.O_RDONLY | NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=fd)
        with os.fdopen(source, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > maximum:
                raise ValueError(f"Archivo de estado no válido: {path}")
            content = stream.read(info.st_size + 1)
            after = os.fstat(stream.fileno())
            if len(content) != info.st_size or (identity(after), after.st_mtime_ns, after.st_ctime_ns) != (identity(info), info.st_mtime_ns, info.st_ctime_ns):
                raise ValueError(f"Archivo de estado modificado: {path}")
            return content


def sync_tree(path, expected):
    for relative, kind, *_ in reversed(expected):
        entry = path if relative == "." else path / relative
        if kind == "dir":
            sync_directory(entry)
        else:
            with parent_fd(entry) as parent:
                fd = os.open(entry.name if parent is not None else entry, (os.O_RDONLY if LINUX else os.O_RDWR) | NOFOLLOW, dir_fd=parent)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
    sync_directory(path.parent)
    if snapshot(path) != expected:
        raise ValueError("Contenido cambiado antes de publicarlo")


def copy_verified(source, target, expected):
    if snapshot(source) != expected or expected is None or snapshot(target) is not None:
        raise ValueError("Precondiciones de copia cambiaron")
    ensure_directory(target.parent)
    for relative, kind, size, digest, mode in expected:
        src = source if relative == "." else source / relative
        dst = target if relative == "." else target / relative
        if kind == "dir":
            mkdir(dst, mode)
            continue
        with parent_fd(src) as from_fd, parent_fd(dst) as to_fd:
            incoming = os.open(src.name if from_fd is not None else src, os.O_RDONLY | NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=from_fd)
            with os.fdopen(incoming, "rb") as reader:
                observed = os.fstat(reader.fileno())
                if not stat.S_ISREG(observed.st_mode) or observed.st_nlink != 1 or observed.st_size != size:
                    raise ValueError("El archivo origen cambió")
                outgoing = os.open(dst.name if to_fd is not None else dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, mode, dir_fd=to_fd)
                with os.fdopen(outgoing, "wb") as writer:
                    checksum = hashlib.sha256()
                    while chunk := reader.read(1024 * 1024):
                        checksum.update(chunk)
                        writer.write(chunk)
                    if checksum.hexdigest() != digest:
                        raise ValueError("El archivo copiado no conserva su huella")
                    if LINUX:
                        os.fchmod(writer.fileno(), mode)
                    writer.flush()
                    os.fsync(writer.fileno())
                if to_fd is not None:
                    os.fsync(to_fd)
    if snapshot(target) != expected or snapshot(source) != expected:
        raise ValueError("Origen o copia cambiaron durante el respaldo")


def unlink(path, expected):
    if snapshot(path) != expected:
        raise ValueError(f"Archivo cambiado: {path}")
    with parent_fd(path) as fd:
        os.unlink(path.name if fd is not None else path, dir_fd=fd)
        if fd is not None:
            os.fsync(fd)


def remove_verified(path, expected, partial=False):
    actual = snapshot(path)
    if actual is None:
        return
    if actual != expected and (not partial or any(entry not in expected for entry in actual)):
        raise ValueError(f"Contenido inesperado en {path}; se conservó")
    for relative, kind, size, digest, mode in reversed(actual):
        target = path if relative == "." else path / relative
        if kind == "file":
            unlink(target, [[".", kind, size, digest, mode]])
        else:
            with parent_fd(target) as fd:
                os.rmdir(target.name if fd is not None else target, dir_fd=fd)
                if fd is not None:
                    os.fsync(fd)
