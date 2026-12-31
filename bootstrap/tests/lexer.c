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
    lexer_t lexer = source(invalid[i]);
    token_t token;
    assert(lexer_next(&lexer, &token) == ERROR_LEXER);
    assert(token.type.value == TOKEN_TYPE_ERROR && lexer.error);
    assert(token.begin == 0 && token.end > 0 && token.end <= lexer.text.len);
  }
}

int main(void) {
  lexer_t empty = {0};
  expect(&empty, TOKEN_TYPE_EOF, "", 1, 1);
  test_tokens();
  test_trivia_and_literals();
  test_errors();
  puts("Lexer tests passed");
}
