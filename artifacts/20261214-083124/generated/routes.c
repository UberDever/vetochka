#include "choose.h"

struct answer choose(const unsigned char *path, size_t count)
{
    (void)path;
    (void)count;
    if (count == 0 || path == NULL || *path > 1)
        return (struct answer){ NULL, 0 };
    --count;
    if (*path++ == 0) {
        if (count == 0 || path == NULL || *path > 1)
            return (struct answer){ NULL, 0 };
        --count;
        if (*path++ == 0) {
            static const char bytes[] = "GET";
            return (struct answer){ bytes, sizeof bytes - 1 };
        } else {
            return (struct answer){ NULL, 0 };
        }
    } else {
        if (count == 0 || path == NULL || *path > 1)
            return (struct answer){ NULL, 0 };
        --count;
        if (*path++ == 0) {
            static const char bytes[] = "GET";
            return (struct answer){ bytes, sizeof bytes - 1 };
        } else {
            static const char bytes[] = "POST";
            return (struct answer){ bytes, sizeof bytes - 1 };
        }
    }
}
