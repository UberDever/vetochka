#include <assert.h>
#include "tree.h"

int main(void)
{
    Tree pair = Tree_Pair_make(5, -2);
    Tree link = Tree_Link_make(&pair);
    Tree both = Tree_Both_make(10, &pair, &link);

    assert(sum(&pair) == 3);
    assert(sum(&link) == 3);
    assert(sum(&both) == 16);
    return 0;
}
