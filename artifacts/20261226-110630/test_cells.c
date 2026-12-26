// cc -Ibootstrap artifacts/20261226-110630/test_cells.c bootstrap/headeronly.c -o /tmp/test_cells
#define main bootstrap_main
#include "bootstrap.c"
#undef main
#include <assert.h>
#include <string.h>

static void check(size_t capacity, unsigned occupied, size_t start, size_t count) {
  u16 data[10], expected[10];
  for (size_t i = 0; i < capacity; ++i) {
    data[i] = expected[i] = (occupied & (1u << i)) ? CELL_MAKE(CELL_TYPE_FORK, 8191)
                                                   : CELL_MAKE(CELL_TYPE_EMPTY, i * 19);
  }

  cells_t cells = {.data = data, .capacity = capacity};
  size_t cursor = start;
  error_t err = cells_alloc_cell(&cells, &cursor, count == 2);
  unsigned mask = (1u << count) - 1;
  for (size_t step = 0; step < capacity; ++step) {
    size_t i = (start + step) % capacity;
    if (i + count > capacity || (occupied & (mask << i))) { continue; }
    assert(err == ERROR_NIL && cursor == i);
    for (size_t j = 0; j < count; ++j) { expected[i + j] = CELL_TYPE_LEAF; }
    assert(memcmp(expected, data, capacity * sizeof(u16)) == 0);
    return;
  }
  assert(err == ERROR_NOMEM && cursor == start);
  assert(memcmp(expected, data, capacity * sizeof(u16)) == 0);
}

int main(void) {
  cells_t* heap = NULL;
  size_t cursor = 0;
  assert(cells_create(&heap, 8) == ERROR_NIL);
  heap->data[7] = CELL_TYPE_LEAF;
  assert(cells_alloc_cell(heap, &cursor, true) == ERROR_NIL && cursor == 0);
  assert(cells_alloc_cell(heap, &cursor, false) == ERROR_NIL && cursor == 2);
  assert(cells_alloc_cell(heap, NULL, false) == ERROR_INVALID_PARAM);
  assert(cells_alloc_cell(NULL, &cursor, false) == ERROR_INVALID_PARAM);
  cursor = 8;
  assert(cells_alloc_cell(heap, &cursor, false) == ERROR_OUT_OF_BOUNDS && cursor == 8);
  cells_destroy(&heap);
  assert(!heap);

  size_t checks = 0;
  for (size_t n = 1; n <= 10; ++n) {
    for (unsigned mask = 0; mask < (1u << n); ++mask) {
      for (size_t start = 0; start < n; ++start) {
        check(n, mask, start, 1);
        check(n, mask, start, 2);
        checks += 2;
      }
    }
  }
  printf("%zu cases passed\n", checks);
}
