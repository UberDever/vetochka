/* An independent client of the generated function. Print one result per path. */
#include "choose.h"
#include <stdio.h>
#include <string.h>

int main(int argc, char **argv)
{
    for (int i = 1; i < argc; ++i) {
        size_t n = strlen(argv[i]);
        unsigned char *path = (unsigned char *)argv[i];
        for (size_t j = 0; j < n; ++j)
            path[j] -= '0';
        struct answer got = choose(n ? path : NULL, n);
        if (!got.bytes) {
            if (got.size != 0)
                return 1;
            puts("-");
        } else {
            for (size_t j = 0; j < got.size; ++j)
                printf("%02x", (unsigned int)(unsigned char)got.bytes[j]);
            putchar('\n');
        }
    }
    return 0;
}
