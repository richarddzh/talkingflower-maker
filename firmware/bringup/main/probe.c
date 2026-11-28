#include "probe.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#ifdef _WIN32
#include <io.h>
#define fsync _commit
#else
#define O_BINARY 0
#endif

bool probe_file(const char *path, const uint8_t *payload, size_t size)
{
    uint8_t readback[513];
    if (!size || size >= sizeof(readback)) return false;
    int fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_BINARY, 0600);
    if (fd < 0) {
        printf("SD WRITE: exclusive create refused (%s); no cleanup: %s\n", strerror(errno), path);
        return false;
    }
    printf("SD WRITE: created %s\n", path);
    bool ok = write(fd, payload, size) == (ssize_t)size && fsync(fd) == 0;
    if (close(fd) != 0) ok = false;
    if (ok) {
        fd = open(path, O_RDONLY | O_BINARY);
        ok = fd >= 0;
        if (ok) {
            ok = read(fd, readback, size + 1) == (ssize_t)size &&
                 memcmp(payload, readback, size) == 0;
            if (close(fd) != 0) ok = false;
        }
    }
    // On uncertain I/O or media replacement never try to delete an unverified path.
    if (!ok || unlink(path) != 0) {
        printf("SD WRITE: verification/cleanup FAILED; inspect %s on the original card\n", path);
        return false;
    }
    printf("SD WRITE: %u bytes synced, reopened, matched and removed\n", (unsigned)size);
    return true;
}
