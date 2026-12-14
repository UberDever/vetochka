#ifndef VETOCHKA_CHOOSE_H
#define VETOCHKA_CHOOSE_H

#include <stddef.h>

struct answer {
    const char *bytes;   /* Static storage, NULL for a miss. */
    size_t size;         /* Bytes before the extra terminator, including any NULs. */
};

/* One byte per decision, 0 left or 1 right. A terminal ignores any suffix. */
struct answer choose(const unsigned char *path, size_t count);

#endif
