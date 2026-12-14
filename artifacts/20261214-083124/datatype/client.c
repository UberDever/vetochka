#include <assert.h>
#include "tree.h"

int main(void)
{
    Tree left = Tree_Leaf_make(2);
    Tree right = Tree_Leaf_make(3);
    Tree root = Tree_Node_make(&left, 5, &right);
    Tree deeper = Tree_Node_make(&root, 7, &right);

    assert(sum(&left) == 2);
    assert(sum(&root) == 10);
    assert(sum(&deeper) == 20);
    return 0;
}
