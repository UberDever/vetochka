
#include "config.h"
#include "flag.h"
#include "nob.h"
#include <stddef.h>
#include <stdio.h>

#if 1 // section: domain

typedef unsigned char byte;

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uintptr_t u64;

typedef int8_t i8;
typedef int16_t i16;
typedef int32_t i32;
typedef intptr_t i64;

#define OPT_T(T)                                                                                   \
  struct opt_##T {                                                                                 \
    bool has_value;                                                                                \
    T value;                                                                                       \
  }

OPT_T(size_t);

#define PAIR_T(T1, T2)                                                                             \
  struct pair_##T1##_##T2 {                                                                        \
    T1 first;                                                                                      \
    T2 second;                                                                                     \
  }

PAIR_T(size_t, size_t);

#define CTOR(T, ...)                                                                               \
  (T) {                                                                                            \
    __VA_ARGS__                                                                                    \
  }

typedef struct span_byte_t {
  byte* data;
  u64 len;
} span_byte_t;

typedef struct span_cbyte_t {
  const byte* data;
  u64 len;
} span_cbyte_t;

typedef struct {
  size_t* items;
  size_t count;
  size_t capacity;

} da_size_t;

typedef i32 error_t;

typedef void* opaque_t;

#define ERROR_NIL           0
#define ERROR_GENERIC       -1
#define ERROR_INVALID_PARAM -2
#define ERROR_OUT_OF_BOUNDS -3
#define ERROR_OVERFLOW      -4
#define ERROR_NOMEM         -5
#define ERROR_INTERNAL      -6

void debug(const char* file, int line, const char* fmt, ...) NOB_PRINTF_FORMAT(3, 4);

void debug(const char* file, int line, const char* fmt, ...) {
  va_list args;

  fprintf(stderr, "[DEBUG] %s:%d ", file, line);

  va_start(args, fmt);
  vfprintf(stderr, fmt, args);
  va_end(args);

  fputc('\n', stderr);
}

#define DEBUG(...) debug(__FILE__, __LINE__, __VA_ARGS__)

#define CELL_TYPE_EMPTY (u8)0
#define CELL_TYPE_LEAF  (u8)1
#define CELL_TYPE_FORK  (u8)2

#define CELL_TAG(cell)                   ((u8)((cell) & 0b111))
#define CELL_PAYLOAD(cell)               ((u16)((cell) >> 3))
#define CELL_MAKE(tag, payload)          ((u16)(((payload) << 3) | (tag)))
#define CELL_WITH_PAYLOAD(cell, payload) CELL_MAKE(CELL_TAG(cell), (payload))

#endif // section: domain

#if 1 // section: parse

#endif // section: parse

#if 1 // section: cells

typedef struct {
  // TODO:
} fruits_t;

typedef struct {
  u16* data;
  fruits_t fruits;
  size_t capacity;
} cells_t;

error_t cells_create(cells_t** self, size_t capacity) {
  if (!self) { return ERROR_INVALID_PARAM; }
  *self = calloc(1, sizeof(cells_t));
  if (!(*self)) { return ERROR_NOMEM; }
  (*self)->data = calloc(capacity, sizeof *(*self)->data);
  if (!(*self)->data) {
    free(*self);
    *self = NULL;
    return ERROR_NOMEM;
  }

  (*self)->capacity = capacity;
  return ERROR_NIL;
}

void cells_destroy(cells_t** self) {
  if (!self || !(*self)) { return; }
  free((*self)->data);
  free(*self);
  *self = NULL;
}

// Start at *next_cell. On success it holds the first index of one or two new leaves.
error_t cells_alloc_cell(cells_t* self, size_t* next_empty, bool alloc_two) {
  if (!self || !next_empty) { return ERROR_INVALID_PARAM; }
  if (self->capacity == 0) { return ERROR_NOMEM; }
  if (!self->data) { return ERROR_INVALID_PARAM; }
  if (*next_empty >= self->capacity) { return ERROR_OUT_OF_BOUNDS; }

  size_t i = *next_empty;
  for (size_t scanned = 0; scanned < self->capacity; ++scanned, ++i) {
    if (i == self->capacity) { i = 0; }
    if (CELL_TAG(self->data[i]) != CELL_TYPE_EMPTY) { continue; }
    if (alloc_two) {
      if (i + 1 == self->capacity || CELL_TAG(self->data[i + 1]) != CELL_TYPE_EMPTY) { continue; }
      self->data[i + 1] = CELL_TYPE_LEAF;
    }
    self->data[i] = CELL_TYPE_LEAF;
    *next_empty = i;
    return ERROR_NIL;
  }

  return ERROR_NOMEM;
}

#endif

int main(int argc, char** argv) {
  char* root_program = NULL;
  error_t err = ERROR_NIL;

  flag_str_var(&root_program, "file", NULL, "");
  bool result = flag_parse(argc, argv);
  result = result && root_program != NULL;

  if (!result) {
    fprintf(stderr, "Usage: %s [OPTIONS]\n", flag_program_name());
    flag_print_options(stderr);
    flag_print_error(stderr);
    return 1;
  }

  // Nob_String_View program_contents;

  // Nob_String_Builder sb = {0};
  // if (!nob_read_entire_file(root_program, &sb)) { return_defer(false); }
  // program_contents = nob_sb_to_sv(sb);

  // DEBUG(SV_Fmt, SV_Arg(program_contents));

  cells_t* cells;
  err = cells_create(&cells, 128);
  if (err != ERROR_NIL) { return_defer(false); }

defer:
  // nob_sb_free(sb);
  cells_destroy(&cells);

  return !result;
}
