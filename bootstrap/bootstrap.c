
#include "config.h"
#include "flag.h"
#include "nob.h"
#include <assert.h>
#include <ctype.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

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
#define ERROR_LEXER         -7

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

/* ---------- generic typed-enum generator ---------- */

#define TENUM_ENUM_CONST_(PREFIX, NAME, VALUE, STR) PREFIX##_##NAME = VALUE,

#define TENUM_VALID_CASE_(PREFIX, NAME, VALUE, STR) case PREFIX##_##NAME:

#define TENUM_STR_CASE_(PREFIX, NAME, VALUE, STR)                                                  \
  case PREFIX##_##NAME: return STR;

#define DECL_TYPED_ENUM(TYPE, STORAGE, PREFIX, ITEMS)                                              \
  typedef struct {                                                                                 \
    STORAGE value;                                                                                 \
  } TYPE;                                                                                          \
                                                                                                   \
  enum { ITEMS(TENUM_ENUM_CONST_, PREFIX) PREFIX##_COUNT };                                        \
                                                                                                   \
  static inline bool TYPE##_is_valid_raw(STORAGE value) {                                          \
    switch (value) {                                                                               \
      ITEMS(TENUM_VALID_CASE_, PREFIX)                                                             \
      return true;                                                                                 \
      default: return false;                                                                       \
    }                                                                                              \
  }                                                                                                \
                                                                                                   \
  static inline const char* TYPE##_str(TYPE x) {                                                   \
    switch (x.value) {                                                                             \
      ITEMS(TENUM_STR_CASE_, PREFIX)                                                               \
      default: return "<invalid>";                                                                 \
    }                                                                                              \
  }

#define CELL_TYPE_EMPTY (u8)0
#define CELL_TYPE_LEAF  (u8)1
#define CELL_TYPE_FORK  (u8)2

#define CELL_TAG(cell)                   ((u8)((cell) & 0b111))
#define CELL_PAYLOAD(cell)               ((u16)((cell) >> 3))
#define CELL_MAKE(tag, payload)          ((u16)(((payload) << 3) | (tag)))
#define CELL_WITH_PAYLOAD(cell, payload) CELL_MAKE(CELL_TAG(cell), (payload))

#endif // section: domain

#if 1 // section: parse

#define TOKEN_TYPE_ITEMS(X, P)                                                                     \
  X(P, NIL, 0, "~")                                                                                \
  X(P, LPAREN, 1, "(")                                                                             \
  X(P, RPAREN, 2, ")")                                                                             \
  X(P, LBRACKET, 3, "[")                                                                           \
  X(P, RBRACKET, 4, "]")                                                                           \
  X(P, COMMA, 5, ",")                                                                              \
  X(P, IDENTIFIER, 6, "identifier")                                                                \
  X(P, SYMBOL, 7, "symbol")                                                                        \
  X(P, FORK, 8, "~(")                                                                              \
  X(P, STRING, 9, "string")                                                                        \
  X(P, BYTES, 10, "bytes")                                                                         \
  X(P, EOF, 11, "end of input")                                                                    \
  X(P, ERROR, 12, "invalid token")

DECL_TYPED_ENUM(token_type_t, u8, TOKEN_TYPE, TOKEN_TYPE_ITEMS)

typedef struct {
  // Byte range [begin, end), one-based line and byte column.
  size_t begin, end, line, col;
  token_type_t type;
} token_t;

typedef struct {
  span_cbyte_t text;
  size_t pos, line, col;
  const char* error;
} lexer_t;

// Offset zero reads the current byte. EOF is distinct from every byte value.
static inline int lexer_peek(const lexer_t* self, size_t offset) {
  if (self->pos >= self->text.len || offset >= self->text.len - self->pos) { return EOF; }
  return self->text.data[self->pos + offset];
}

static int lexer_advance(lexer_t* self) {
  int c = lexer_peek(self, 0);
  if (c == EOF) { return EOF; }
  ++self->pos;
  if (c == '\r' || c == '\n') {
    if (c == '\r' && lexer_peek(self, 0) == '\n') { ++self->pos; }
    ++self->line;
    self->col = 1;
  } else {
    ++self->col;
  }
  return c;
}

// Only strings and comments can contain non-ASCII source characters.
static bool lexer_advance_utf8(lexer_t* self) {
  int c = lexer_advance(self);
  if (c < 0x80) { return c != EOF; }
  if (c < 0xc2 || c > 0xf4) { return false; }

  // Exclude overlong sequences, surrogates and code points above U+10FFFF.
  int second = lexer_peek(self, 0);
  if ((c == 0xe0 && second < 0xa0) || (c == 0xed && second > 0x9f) || (c == 0xf0 && second < 0x90)
      || (c == 0xf4 && second > 0x8f)) {
    return false;
  }
  int remaining = c < 0xe0 ? 1 : c < 0xf0 ? 2 : 3;
  while (remaining--) {
    int b = lexer_peek(self, 0);
    if (b < 0x80 || b > 0xbf) { return false; }
    lexer_advance(self);
  }
  return true;
}

static bool lexer_is_hws(int c) {
  return c == ' ' || c == '\t' || c == '\v' || c == '\f';
}

static bool lexer_is_newline(int c) {
  return c == '\r' || c == '\n';
}

static bool lexer_is_identifier_start(int c) {
  return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' || c == '$';
}

static bool lexer_is_identifier_continue(int c) {
  return lexer_is_identifier_start(c) || isdigit(c) || (c > 0 && strchr("?'+-*/%<>!&", c));
}

static void lexer_scan_identifier(lexer_t* self) {
  while (lexer_is_identifier_continue(lexer_peek(self, 0))) {
    lexer_advance(self);
  }
}

static const char* lexer_scan_symbol(lexer_t* self) {
  if (lexer_is_identifier_start(lexer_peek(self, 0))) {
    lexer_scan_identifier(self);
    return NULL;
  }

  size_t start = self->pos;
  int c;
  while ((c = lexer_peek(self, 0)) > 0 && strchr("=+-*/%<>!&|:^", c)) {
    lexer_advance(self);
  }
  if (self->pos == start) { return "expected a name or operator after '.'"; }
  if (self->pos == start + 1 && self->text.data[start] == ':') {
    return "a lone ':' is not a symbol operator";
  }
  return NULL;
}

static const char* lexer_scan_string(lexer_t* self) {
  // { was already scanned
  size_t depth = 1;
  while (depth) {
    int c = lexer_peek(self, 0);
    if (c == EOF) { return "unterminated string"; }
    if (c == '{') { ++depth; }
    if (c == '}') { --depth; }
    if (!lexer_advance_utf8(self)) { return "invalid UTF-8 in string"; }
  }
  return NULL;
}

static const char* lexer_scan_bytes(lexer_t* self) {
  // { was already scanned
  for (;;) {
    int c = lexer_advance(self);
    if (c == EOF) { return "unterminated byte array"; }
    if (c == '}') { return NULL; }
    if (lexer_is_hws(c) || lexer_is_newline(c)) { continue; }
    if (!isxdigit(c) || !isxdigit(lexer_peek(self, 0))) { return "expected a pair of hex digits"; }
    lexer_advance(self);
  }
}

static const char* lexer_skip_block_comment(lexer_t* self) {
  // Skip the opening '#|'.
  lexer_advance(self);
  lexer_advance(self);
  size_t depth = 1;
  while (depth) {
    int c = lexer_peek(self, 0);
    if (c == EOF) { return "unterminated block comment"; }
    if (c == '#' && lexer_peek(self, 1) == '|') {
      ++depth;
      lexer_advance(self);
      lexer_advance(self);
    } else if (c == '|' && lexer_peek(self, 1) == '#') {
      --depth;
      lexer_advance(self);
      lexer_advance(self);
    } else if (!lexer_advance_utf8(self)) {
      return "invalid UTF-8 in comment";
    }
  }
  return NULL;
}

static const char* lexer_skip_trivia(lexer_t* self, token_t* out) {
  for (;;) {
    int c = lexer_peek(self, 0);
    while (lexer_is_hws(c) || lexer_is_newline(c)) {
      lexer_advance(self);
      c = lexer_peek(self, 0);
    }

    // Keep the opening position for diagnostics if this trivia is malformed.
    *out = (token_t){.begin = self->pos, .line = self->line, .col = self->col};
    if (c != '#') { return NULL; }
    if (lexer_peek(self, 1) == '|') {
      const char* error = lexer_skip_block_comment(self);
      if (error) { return error; }
      continue;
    }

    // line comment
    while ((c = lexer_peek(self, 0)) != EOF && !lexer_is_newline(c)) {
      if (!lexer_advance_utf8(self)) { return "invalid UTF-8 in comment"; }
    }
  }
}

static const char* lexer_scan_token(lexer_t* self, token_t* out) {
  out->type.value = TOKEN_TYPE_COUNT;
  int c = lexer_advance(self);
  switch (c) {
    case EOF: out->type.value = TOKEN_TYPE_EOF; break;
    case '(': out->type.value = TOKEN_TYPE_LPAREN; break;
    case ')': out->type.value = TOKEN_TYPE_RPAREN; break;
    case '[': out->type.value = TOKEN_TYPE_LBRACKET; break;
    case ']': out->type.value = TOKEN_TYPE_RBRACKET; break;
    case ',': out->type.value = TOKEN_TYPE_COMMA; break;
    case '~':
      if (lexer_peek(self, 0) == '(') {
        lexer_advance(self);
        out->type.value = TOKEN_TYPE_FORK;
      } else if (lexer_peek(self, 0) == '{') {
        lexer_advance(self);
        out->type.value = TOKEN_TYPE_BYTES;
        return lexer_scan_bytes(self);
      } else {
        out->type.value = TOKEN_TYPE_NIL;
      }
      break;
    case '{': out->type.value = TOKEN_TYPE_STRING; return lexer_scan_string(self);
    case '.': out->type.value = TOKEN_TYPE_SYMBOL; return lexer_scan_symbol(self);
    default:
      if (!lexer_is_identifier_start(c)) { return "unexpected character"; }
      out->type.value = TOKEN_TYPE_IDENTIFIER;
      lexer_scan_identifier(self);
  }
  return NULL;
}

// Initialize with (lexer_t){.text = source}. Stop on error or TOKEN_TYPE_EOF.
error_t lexer_next(lexer_t* self, token_t* out) {
  if (!self || !out || (!self->text.data && self->text.len)) { return ERROR_INVALID_PARAM; }
  if (!self->line) { self->line = self->col = 1; }
  self->error = lexer_skip_trivia(self, out);
  if (!self->error) { self->error = lexer_scan_token(self, out); }
  out->end = self->pos;
  if (self->error) {
    out->type.value = TOKEN_TYPE_ERROR;
    return ERROR_LEXER;
  }
  assert(token_type_t_is_valid_raw(out->type.value));
  return ERROR_NIL;
}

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
  bool show_tokens = false;

  flag_str_var(&root_program, "file", NULL, "v0 source file");
  flag_bool_var(&show_tokens, "tokens", false, "Print token locations, kinds and byte ranges");
  bool result = flag_parse(argc, argv);
  result = result && root_program != NULL;

  if (!result) {
    fprintf(stderr, "Usage: %s [OPTIONS]\n", flag_program_name());
    flag_print_options(stderr);
    flag_print_error(stderr);
    return 1;
  }

  cells_t* cells = NULL;
  Nob_String_Builder sb = {0};
  if (!nob_read_entire_file(root_program, &sb)) { return_defer(false); }

  lexer_t lexer = {.text = {(const byte*)sb.items, sb.count}};
  token_t token;
  do {
    if (lexer_next(&lexer, &token) != ERROR_NIL) {
      fprintf(stderr, "%s:%zu:%zu: %s\n", root_program, token.line, token.col, lexer.error);
      return_defer(false);
    }
    if (show_tokens) {
      printf(
          "%zu:%zu\t%s\t[%zu,%zu)\n",
          token.line,
          token.col,
          token_type_t_str(token.type),
          token.begin,
          token.end);
    }
  } while (token.type.value != TOKEN_TYPE_EOF);

  if (cells_create(&cells, 128) != ERROR_NIL) { return_defer(false); }

defer:
  nob_sb_free(sb);
  cells_destroy(&cells);

  return !result;
}
