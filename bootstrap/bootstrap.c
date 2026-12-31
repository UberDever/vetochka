
#include "config.h"
#include "flag.h"
#include "nob.h"
#include <assert.h>
#include <ctype.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

// #region domain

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

#define ERROR_DEPTH 16
#define ERROR_WIDTH 256

static struct {
  char messages[ERROR_DEPTH][ERROR_WIDTH];
  size_t count;
} errors;

void errors_clear(void) {
  errors.count = 0;
}

void errors_push(const char* fmt, ...) NOB_PRINTF_FORMAT(1, 2);

void errors_push(const char* fmt, ...) {
  // Keep the original cause if the stack fills up.
  if (errors.count == ERROR_DEPTH) { return; }
  va_list args;
  va_start(args, fmt);
  int n = vsnprintf(errors.messages[errors.count], ERROR_WIDTH, fmt, args);
  va_end(args);
  if (n >= 0) { ++errors.count; }
}

void errors_print(FILE* stream) {
  for (size_t i = 0; i < errors.count; ++i) {
    fprintf(stream, "%s\n", errors.messages[i]);
  }
}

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

// #endregion domain

// #region lexer

#define TOKEN_TYPE_ITEMS(X, P)                                                                     \
  X(P, LEAF, 0, "~")                                                                               \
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
  X(P, INTEGER, 11, "integer")                                                                     \
  X(P, EOF, 12, "end of input")                                                                    \
  X(P, ERROR, 13, "invalid token")

DECL_TYPED_ENUM(token_type_t, u8, TOKEN_TYPE, TOKEN_TYPE_ITEMS)

typedef struct {
  // Byte range [begin, end), one-based line and byte column.
  size_t begin, end, line, col;
  token_type_t type;
} token_t;

// no explicit lifetime, simply a view over text span
typedef struct {
  span_cbyte_t text;
  size_t pos, line, col;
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

static error_t lexer_expected(size_t line, size_t col, const char* expected, int got) {
  if (got == EOF) {
    errors_push("%zu:%zu: expected %s, got end of input", line, col, expected);
  } else if (got >= ' ' && got <= '~') {
    errors_push("%zu:%zu: expected %s, got '%c' (0x%02X)", line, col, expected, got, (unsigned)got);
  } else {
    errors_push("%zu:%zu: expected %s, got byte 0x%02X", line, col, expected, (unsigned)got);
  }
  return ERROR_GENERIC;
}

static error_t lexer_unterminated(
    const lexer_t* self, const token_t* start, const char* kind, const char* close, size_t depth) {
  errors_push(
      "%zu:%zu: unterminated %s opened at %zu:%zu, missing %zu '%s'",
      self->line,
      self->col,
      kind,
      start->line,
      start->col,
      depth,
      close);
  return ERROR_GENERIC;
}

// Only strings and comments can contain non-ASCII source characters.
static error_t lexer_advance_utf8(lexer_t* self, const char* context) {
  int c = lexer_advance(self);
  if (c == EOF) { return lexer_expected(self->line, self->col, "a UTF-8 character", c); }
  if (c < 0x80) { return ERROR_NIL; }
  if (c < 0xc2 || c > 0xf4) {
    errors_push(
        "%zu:%zu: invalid UTF-8 lead byte 0x%02X in %s",
        self->line,
        self->col - 1,
        (unsigned)c,
        context);
    return ERROR_GENERIC;
  }

  // Exclude overlong sequences, surrogates and code points above U+10FFFF.
  int min = 0x80;
  int max = 0xbf;
  int remaining = 1;
  if (c >= 0xf0) {
    remaining = 3;
    if (c == 0xf0) { min = 0x90; }
    if (c == 0xf4) { max = 0x8f; }
  } else if (c >= 0xe0) {
    remaining = 2;
    if (c == 0xe0) { min = 0xa0; }
    if (c == 0xed) { max = 0x9f; }
  }
  while (remaining--) {
    int b = lexer_peek(self, 0);
    if (b == EOF) {
      errors_push(
          "%zu:%zu: incomplete UTF-8 in %s, missing %d byte%s",
          self->line,
          self->col,
          context,
          remaining + 1,
          remaining ? "s" : "");
      return ERROR_GENERIC;
    }
    if (b < min || b > max) {
      errors_push(
          "%zu:%zu: invalid UTF-8 in %s, expected 0x%02X..0x%02X, got 0x%02X",
          self->line,
          self->col,
          context,
          (unsigned)min,
          (unsigned)max,
          (unsigned)b);
      return ERROR_GENERIC;
    }
    lexer_advance(self);
    min = 0x80;
    max = 0xbf;
  }
  return ERROR_NIL;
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

static error_t lexer_scan_symbol(lexer_t* self) {
  if (lexer_is_identifier_start(lexer_peek(self, 0))) {
    lexer_scan_identifier(self);
    return ERROR_NIL;
  }

  size_t start = self->pos;
  int c;
  while ((c = lexer_peek(self, 0)) > 0 && strchr("=+-*/%<>!&|:^", c)) {
    lexer_advance(self);
  }
  if (self->pos == start) {
    return lexer_expected(self->line, self->col, "a name or operator after '.'", c);
  }
  if (self->pos == start + 1 && self->text.data[start] == ':') {
    errors_push(
        "%zu:%zu: invalid symbol '.:', a lone ':' cannot name an operator",
        self->line,
        self->col - 1);
    return ERROR_GENERIC;
  }
  return ERROR_NIL;
}

static error_t lexer_scan_string(lexer_t* self, const token_t* start) {
  // { was already scanned
  size_t depth = 1;
  while (depth) {
    int c = lexer_peek(self, 0);
    if (c == EOF) { return lexer_unterminated(self, start, "string", "}", depth); }
    if (c == '{') { ++depth; }
    if (c == '}') { --depth; }
    error_t err = lexer_advance_utf8(self, "string");
    if (err != ERROR_NIL) { return err; }
  }
  return ERROR_NIL;
}

static error_t lexer_scan_bytes(lexer_t* self, const token_t* start) {
  // { was already scanned
  for (;;) {
    int c = lexer_advance(self);
    if (c == EOF) { return lexer_unterminated(self, start, "byte array", "}", 1); }
    if (c == '}') { return ERROR_NIL; }
    if (lexer_is_hws(c) || lexer_is_newline(c)) { continue; }
    if (!isxdigit(c)) { return lexer_expected(self->line, self->col - 1, "a hex byte or '}'", c); }
    int second = lexer_peek(self, 0);
    if (!isxdigit(second)) {
      return lexer_expected(self->line, self->col, "a second hex digit", second);
    }
    lexer_advance(self);
  }
}

static error_t lexer_skip_block_comment(lexer_t* self, const token_t* start) {
  // Skip the opening '#|'.
  lexer_advance(self);
  lexer_advance(self);
  size_t depth = 1;
  while (depth) {
    int c = lexer_peek(self, 0);
    if (c == EOF) { return lexer_unterminated(self, start, "block comment", "|#", depth); }
    if (c == '#' && lexer_peek(self, 1) == '|') {
      ++depth;
      lexer_advance(self);
      lexer_advance(self);
    } else if (c == '|' && lexer_peek(self, 1) == '#') {
      --depth;
      lexer_advance(self);
      lexer_advance(self);
    } else {
      error_t err = lexer_advance_utf8(self, "block comment");
      if (err != ERROR_NIL) { return err; }
    }
  }
  return ERROR_NIL;
}

static error_t lexer_skip_trivia(lexer_t* self, token_t* out) {
  for (;;) {
    int c = lexer_peek(self, 0);
    while (lexer_is_hws(c) || lexer_is_newline(c)) {
      lexer_advance(self);
      c = lexer_peek(self, 0);
    }

    // Keep the opening position for diagnostics if this trivia is malformed.
    *out = (token_t){.begin = self->pos, .line = self->line, .col = self->col};
    if (c != '#') { return ERROR_NIL; }
    if (lexer_peek(self, 1) == '|') {
      error_t err = lexer_skip_block_comment(self, out);
      if (err != ERROR_NIL) { return err; }
      continue;
    }

    // line comment
    while ((c = lexer_peek(self, 0)) != EOF && !lexer_is_newline(c)) {
      error_t err = lexer_advance_utf8(self, "line comment");
      if (err != ERROR_NIL) { return err; }
    }
  }
}

static error_t lexer_scan_token(lexer_t* self, token_t* out) {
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
        return lexer_scan_bytes(self, out);
      } else {
        out->type.value = TOKEN_TYPE_LEAF;
      }
      break;
    case '{': out->type.value = TOKEN_TYPE_STRING; return lexer_scan_string(self, out);
    case '.': out->type.value = TOKEN_TYPE_SYMBOL; return lexer_scan_symbol(self);
    default:
      if (isdigit(c)) {
        while (isdigit(lexer_peek(self, 0))) {
          lexer_advance(self);
        }
        if (c == '0' && self->pos - out->begin > 1) {
          errors_push("%zu:%zu: leading zero in integer literal", out->line, out->col);
          return ERROR_GENERIC;
        }
        out->type.value = TOKEN_TYPE_INTEGER;
        break;
      }
      if (!lexer_is_identifier_start(c)) {
        return lexer_expected(out->line, out->col, "a v0 token", c);
      }
      out->type.value = TOKEN_TYPE_IDENTIFIER;
      lexer_scan_identifier(self);
  }
  return ERROR_NIL;
}

// Initialize with (lexer_t){.text = source}. Stop on error or TOKEN_TYPE_EOF.
error_t lexer_next(lexer_t* self, token_t* out) {
  if (!self || !out || (!self->text.data && self->text.len)) { return ERROR_INVALID_PARAM; }
  if (!self->line) { self->line = self->col = 1; }
  error_t err = lexer_skip_trivia(self, out);
  if (err == ERROR_NIL) { err = lexer_scan_token(self, out); }
  out->end = self->pos;
  if (err != ERROR_NIL) {
    out->type.value = TOKEN_TYPE_ERROR;
    return err;
  }
  assert(token_type_t_is_valid_raw(out->type.value));
  return ERROR_NIL;
}

// #endregion lexer

// #region parser

typedef struct {
  lexer_t lexer;
  token_t current;
  size_t output_index; // TODO: use
} parser_t;

static void parser_debug(parser_t* self) {
  DEBUG(
      "%.*s",
      (int)(self->current.end - self->current.begin),
      self->lexer.text.data + self->current.begin);
}

static error_t parser_expression(parser_t* self, size_t* index_out);
static error_t parser_comma_list(parser_t* self, size_t* index_out);

static error_t parser_expect(parser_t* self, token_type_t type) {
  error_t err = ERROR_NIL;
  if (self->current.type.value != type.value) {
    errors_push(
        "%zu:%zu: expected %s, got %s",
        self->current.line,
        self->current.col,
        token_type_t_str(type),
        token_type_t_str(self->current.type));
    return ERROR_GENERIC;
  }
  err = lexer_next(&self->lexer, &self->current);
  return err;
}

static error_t parser_primary(parser_t* self, size_t* index_out) {
  error_t err = ERROR_NIL;
  if (self->current.type.value == TOKEN_TYPE_IDENTIFIER) {
    parser_debug(self);
    return lexer_next(&self->lexer, &self->current);
  }
  if (self->current.type.value == TOKEN_TYPE_LEAF) {
    parser_debug(self);
    return lexer_next(&self->lexer, &self->current);
  }
  if (self->current.type.value == TOKEN_TYPE_BYTES) {
    parser_debug(self);
    return lexer_next(&self->lexer, &self->current);
  }
  if (self->current.type.value == TOKEN_TYPE_STRING) {
    parser_debug(self);
    return lexer_next(&self->lexer, &self->current);
  }
  if (self->current.type.value == TOKEN_TYPE_SYMBOL) {
    parser_debug(self);
    return lexer_next(&self->lexer, &self->current);
  }
  if (self->current.type.value == TOKEN_TYPE_INTEGER) {
    parser_debug(self);
    return lexer_next(&self->lexer, &self->current);
  }
  if (self->current.type.value == TOKEN_TYPE_LBRACKET) {
    err = lexer_next(&self->lexer, &self->current);
    if (err != ERROR_NIL) { return err; }
    if (self->current.type.value == TOKEN_TYPE_RBRACKET) {
      parser_debug(self);
      return lexer_next(&self->lexer, &self->current);
    }
    err = parser_comma_list(self, index_out);
    if (err != ERROR_NIL) { return err; }
    err = parser_expect(self, (token_type_t){.value = TOKEN_TYPE_RBRACKET});
    if (err != ERROR_NIL) { return err; }
    return err;
  }
  if (self->current.type.value == TOKEN_TYPE_FORK) {
    err = lexer_next(&self->lexer, &self->current);
    if (err != ERROR_NIL) { return err; }
    size_t lhs = 0;
    size_t rhs = 0;
    err = parser_expression(self, &lhs);
    if (err != ERROR_NIL) { return err; }
    err = parser_expect(self, (token_type_t){.value = TOKEN_TYPE_COMMA});
    if (err != ERROR_NIL) { return err; }
    err = parser_expression(self, &rhs);
    if (err != ERROR_NIL) { return err; }
    if (self->current.type.value == TOKEN_TYPE_COMMA) {
      err = lexer_next(&self->lexer, &self->current);
      if (err != ERROR_NIL) { return err; }
    }
    err = parser_expect(self, (token_type_t){.value = TOKEN_TYPE_RPAREN});
    return err;
  }

  if (self->current.type.value != TOKEN_TYPE_LPAREN) {
    errors_push(
        "%zu:%zu: expected an expression of some sort, got %s",
        self->current.line,
        self->current.col,
        token_type_t_str(self->current.type));
    return ERROR_GENERIC;
  }
  err = parser_expect(self, (token_type_t){.value = TOKEN_TYPE_LPAREN});
  if (err != ERROR_NIL) { return err; }
  err = parser_expression(self, index_out);
  if (err != ERROR_NIL) { return err; }
  err = parser_expect(self, (token_type_t){.value = TOKEN_TYPE_RPAREN});
  return err;
}

static error_t parser_postfix(parser_t* self, size_t* index_out) {
  return parser_primary(self, index_out);
}

static error_t parser_prefix(parser_t* self, size_t* index_out) {
  return parser_postfix(self, index_out);
}

static error_t parser_infix(parser_t* self, size_t* index_out) {
  return parser_prefix(self, index_out);
}

static error_t parser_expression(parser_t* self, size_t* index_out) {
  return parser_infix(self, index_out);
}

static error_t parser_comma_list(parser_t* self, size_t* index_out __attribute__((unused))) {
  error_t err = ERROR_NIL;
  while (1) {
    size_t item;
    err = parser_expression(self, &item);
    if (err != ERROR_NIL) { return err; }
    if (self->current.type.value != TOKEN_TYPE_COMMA) { break; }
    err = lexer_next(&self->lexer, &self->current);
    if (err != ERROR_NIL) { return err; }
    if (self->current.type.value == TOKEN_TYPE_RBRACKET) { break; }
  }
  return err;
}

static error_t parser_source(parser_t* self, size_t* index_out) {
  if (!self || (!self->lexer.text.data && self->lexer.text.len)) { return ERROR_INVALID_PARAM; }
  error_t err = lexer_next(&self->lexer, &self->current);
  if (err != ERROR_NIL) {
    errors_push("while parsing source");
    return err;
  }
  while (1) {
    if (self->current.type.value == TOKEN_TYPE_EOF) { return ERROR_NIL; }
    err = parser_expression(self, index_out);
    if (err != ERROR_NIL) { return err; }
  }
  return err;
}

error_t parser_parse(lexer_t lexer, size_t* index_out) {
  parser_t self = {0};
  self.lexer = lexer;

  return parser_source(&self, index_out);
}

// #endregion parser

// #region cells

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

// #endregion cells

int main(int argc, char** argv) {
  errors_clear();
  error_t err;

  char* root_program = NULL;

  flag_str_var(&root_program, "file", NULL, "v0 source file");
  bool result = flag_parse(argc, argv);
  result = result && root_program != NULL;

  if (!result) {
    fprintf(stderr, "Usage: %s [OPTIONS]\n", flag_program_name());
    flag_print_options(stderr);
    flag_print_error(stderr);
    return 1;
  }

  Nob_String_Builder sb = {0};
  if (!nob_read_entire_file(root_program, &sb)) { return_defer(false); }

  lexer_t lexer = {.text = {(const byte*)sb.items, sb.count}};
  size_t root = 0;
  err = parser_parse(lexer, &root);
  if (err != ERROR_NIL) { return_defer(false); }
  // token_t token;
  // do {
  //   if (lexer_next(&lexer, &token) != ERROR_NIL) {
  //     errors_push("while lexing %s", root_program);
  //     return_defer(false);
  //   }
  //   if (show_tokens) {
  //     printf(
  //         "%zu:%zu\t%s\t[%zu,%zu)\n",
  //         token.line,
  //         token.col,
  //         token_type_t_str(token.type),
  //         token.begin,
  //         token.end);
  //   }
  // } while (token.type.value != TOKEN_TYPE_EOF);

defer:
  if (!result) { errors_print(stderr); }
  nob_sb_free(sb);

  return !result;
}
