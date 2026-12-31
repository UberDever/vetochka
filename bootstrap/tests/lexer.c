// cc -Wall -Wextra bootstrap/tests/lexer.c bootstrap/headeronly.c -o build/test-lexer
#define main bootstrap_main
#include "../bootstrap.c"
#undef main
#include <assert.h>

static lexer_t source(const char* text) {
  return (lexer_t){.text = {(const byte*)text, strlen(text)}};
}

static void expect(lexer_t* lexer, u8 kind, const char* text, size_t line, size_t col) {
  token_t token;
  assert(lexer_next(lexer, &token) == ERROR_NIL);
  assert(token.type.value == kind && token.line == line && token.col == col);
  assert(token.begin <= token.end && token.end <= lexer->text.len);
  assert(token.end - token.begin == strlen(text));
  if (*text) { assert(memcmp(lexer->text.data + token.begin, text, strlen(text)) == 0); }
}

static void test_tokens(void) {
  lexer_t lexer = source("~(x-y', [.foo?, ~, .*, .$])\n~ (a) ~{} {}");
  expect(&lexer, TOKEN_TYPE_FORK, "~(", 1, 1);
  expect(&lexer, TOKEN_TYPE_IDENTIFIER, "x-y'", 1, 3);
  expect(&lexer, TOKEN_TYPE_COMMA, ",", 1, 7);
  expect(&lexer, TOKEN_TYPE_LBRACKET, "[", 1, 9);
  expect(&lexer, TOKEN_TYPE_SYMBOL, ".foo?", 1, 10);
  expect(&lexer, TOKEN_TYPE_COMMA, ",", 1, 15);
  expect(&lexer, TOKEN_TYPE_LEAF, "~", 1, 17);
  expect(&lexer, TOKEN_TYPE_COMMA, ",", 1, 18);
  expect(&lexer, TOKEN_TYPE_SYMBOL, ".*", 1, 20);
  expect(&lexer, TOKEN_TYPE_COMMA, ",", 1, 22);
  expect(&lexer, TOKEN_TYPE_SYMBOL, ".$", 1, 24);
  expect(&lexer, TOKEN_TYPE_RBRACKET, "]", 1, 26);
  expect(&lexer, TOKEN_TYPE_RPAREN, ")", 1, 27);
  expect(&lexer, TOKEN_TYPE_LEAF, "~", 2, 1);
  expect(&lexer, TOKEN_TYPE_LPAREN, "(", 2, 3);
  expect(&lexer, TOKEN_TYPE_IDENTIFIER, "a", 2, 4);
  expect(&lexer, TOKEN_TYPE_RPAREN, ")", 2, 5);
  expect(&lexer, TOKEN_TYPE_BYTES, "~{}", 2, 7);
  expect(&lexer, TOKEN_TYPE_STRING, "{}", 2, 11);
  expect(&lexer, TOKEN_TYPE_EOF, "", 2, 13);
  expect(&lexer, TOKEN_TYPE_EOF, "", 2, 13);
}

static void test_integers(void) {
  lexer_t lexer = source("0.to(100), x42\n18446744073709551616");
  expect(&lexer, TOKEN_TYPE_INTEGER, "0", 1, 1);
  expect(&lexer, TOKEN_TYPE_SYMBOL, ".to", 1, 2);
  expect(&lexer, TOKEN_TYPE_LPAREN, "(", 1, 5);
  expect(&lexer, TOKEN_TYPE_INTEGER, "100", 1, 6);
  expect(&lexer, TOKEN_TYPE_RPAREN, ")", 1, 9);
  expect(&lexer, TOKEN_TYPE_COMMA, ",", 1, 10);
  expect(&lexer, TOKEN_TYPE_IDENTIFIER, "x42", 1, 12);
  expect(&lexer, TOKEN_TYPE_INTEGER, "18446744073709551616", 2, 1);
  expect(&lexer, TOKEN_TYPE_EOF, "", 2, 21);
}

static void test_trivia_and_literals(void) {
  lexer_t lexer = source("# first\r\n#| outer #| inner |#\r|# # second\n"
                         "\t{я{#}💯}~{aB00\r\n ff}# last");
  expect(&lexer, TOKEN_TYPE_STRING, "{я{#}💯}", 4, 2);
  expect(&lexer, TOKEN_TYPE_BYTES, "~{aB00\r\n ff}", 4, 13);
  expect(&lexer, TOKEN_TYPE_EOF, "", 5, 11);

  const byte bytes[] = {'{', 0, '}', 'x'};
  lexer = (lexer_t){.text = {bytes, sizeof bytes}};
  token_t token;
  assert(lexer_next(&lexer, &token) == ERROR_NIL);
  assert(token.type.value == TOKEN_TYPE_STRING && token.begin == 0 && token.end == 3);
  expect(&lexer, TOKEN_TYPE_IDENTIFIER, "x", 1, 4);
  expect(&lexer, TOKEN_TYPE_EOF, "", 1, 5);
}

static void test_errors(void) {
  const char* invalid[] = {
      ".", ".:", ". ", "...", "...\n", "... # comment\n", "#|#|x|#", "{nested {}",
      "~{a}", "~{0 0}", "~{xx}", "~{00", "\\(", "=[", "?(", "{\xc0\x80}",
      "{\xed\xa0\x80}", "#\xf4\x90\x80\x80", "#|\xe2\x82", "{\xff}",
  };
  for (size_t i = 0; i < NOB_ARRAY_LEN(invalid); ++i) {
    errors_clear();
    lexer_t lexer = source(invalid[i]);
    token_t token;
    assert(lexer_next(&lexer, &token) == ERROR_GENERIC);
    assert(token.type.value == TOKEN_TYPE_ERROR);
    assert(errors.count == 1);
    assert(token.begin == 0 && token.end > 0 && token.end <= lexer.text.len);
  }
}

static void check_diagnostic(const char* text, const char* message) {
  errors_clear();
  lexer_t lexer = source(text);
  token_t token;
  assert(lexer_next(&lexer, &token) == ERROR_GENERIC);
  assert(errors.count == 1 && !strcmp(errors.messages[0], message));
}

static void test_diagnostics(void) {
  check_diagnostic("042", "1:1: leading zero in integer literal");
  check_diagnostic(".42", "1:2: expected a name or operator after '.', got '4' (0x34)");
  check_diagnostic("\r\n @", "2:2: expected a v0 token, got '@' (0x40)");
  check_diagnostic("~{aa\n 0g}", "2:3: expected a second hex digit, got 'g' (0x67)");
  check_diagnostic("~{F", "1:4: expected a second hex digit, got end of input");
  check_diagnostic("#| #|\n", "2:1: unterminated block comment opened at 1:1, missing 2 '|#'");
  check_diagnostic("{\xed\xa0}", "1:3: invalid UTF-8 in string, expected 0x80..0x9F, got 0xA0");
  check_diagnostic("#\xe2\x82", "1:4: incomplete UTF-8 in line comment, missing 1 byte");
}

static void test_error_stack(void) {
  errors_clear();
  lexer_t lexer = source("\n  {");
  token_t token;
  assert(lexer_next(&lexer, &token) == ERROR_GENERIC);
  assert(token.line == 2 && token.col == 3);
  errors_push("while lexing %s", "test.vf");

  FILE* stream = tmpfile();
  assert(stream);
  errors_print(stream);
  rewind(stream);
  char line[ERROR_WIDTH + 1];
  assert(fgets(line, sizeof line, stream));
  assert(!strcmp(line, "2:4: unterminated string opened at 2:3, missing 1 '}'\n"));
  assert(fgets(line, sizeof line, stream) && !strcmp(line, "while lexing test.vf\n"));
  assert(fgetc(stream) == EOF);
  fclose(stream);

  errors_clear();
  assert(errors.count == 0);
  errors_push("%*s", ERROR_WIDTH + 10, "x");
  assert(strlen(errors.messages[0]) == ERROR_WIDTH - 1);
  for (size_t i = 1; i <= ERROR_DEPTH; ++i) { errors_push("%zu", i); }
  assert(errors.count == ERROR_DEPTH);
  assert(!strcmp(errors.messages[1], "1"));
  errors_clear();
}

int main(void) {
  lexer_t empty = {0};
  expect(&empty, TOKEN_TYPE_EOF, "", 1, 1);
  test_tokens();
  test_integers();
  test_trivia_and_literals();
  test_errors();
  test_diagnostics();
  test_error_stack();
  puts("Lexer tests passed");
}
