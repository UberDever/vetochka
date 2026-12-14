#include <stdint.h>
#include <stdlib.h>

typedef struct Tree Tree;
enum Tree_tag {
    Tree_Leaf,
    Tree_Node,
};
struct Tree {
    enum Tree_tag tag;
    union {
        struct {
            int64_t value;
        } Leaf;
        struct {
            Tree *left;
            int64_t value;
            Tree *right;
        } Node;
    } data;
};

static inline Tree Tree_Leaf_make(int64_t value)
{
    return (Tree){ .tag = Tree_Leaf, .data.Leaf = { .value = value } };
}

static inline Tree Tree_Node_make(Tree *left, int64_t value, Tree *right)
{
    return (Tree){ .tag = Tree_Node, .data.Node = { .left = left, .value = value, .right = right } };
}

static inline int64_t sum(const Tree *tree)
{
    switch (tree->tag) {
    case Tree_Leaf: return 0 + tree->data.Leaf.value;
    case Tree_Node: return 0 + sum(tree->data.Node.left) + tree->data.Node.value + sum(tree->data.Node.right);
    }
    abort();
}
