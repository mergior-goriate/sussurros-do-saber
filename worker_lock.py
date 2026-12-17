"""Local file locking for PDF and video workers."""
import errno
import os


def lock_generation(slot):
    """Take a non-blocking lock, released when the descriptor is closed."""
    if os.name == "nt":
        import msvcrt
        slot.seek(0)
        try:
            msvcrt.locking(slot.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise BlockingIOError("Generation in progress") from error
    else:
        import fcntl
        fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
