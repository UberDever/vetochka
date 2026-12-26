// cc -Wall -Wextra bootstrap/tests/parser.c bootstrap/headeronly.c -o build/test-parser
#define main bootstrap_main
#include "../bootstrap.c"
#undef main

static void check(const char* text, error_t expected, size_t line, size_t col) {
  parser_t parser = {.lexer.text = {(const byte*)text, strlen(text)}};
  error_t result = parser_parse_program(&parser);
  if (result != expected) { fprintf(stderr, "Unexpected result %d for %s\n", result, text); }
  assert(result == expected);
  if (result == ERROR_NIL) {
    assert(!parser.error && parser.current.type.value == TOKEN_TYPE_EOF);
    assert(parser.current.begin == strlen(text));
  } else {
    assert(parser.error && parser.current.line == line && parser.current.col == col);
  }
}

static void test_expressions(void) {
  const char* valid[] = {
      "~", "[]", "((x))", "~(x, ~(y, z),)", "[.a, {a{b}}, ~{00 FF}, ~, [],]",
      "f()", "f(x)(y)", "f(x, y,)", "f[]", "f[x, y,]", "f.name{abc}(.x)",
      "f #| gap |# .name", "(~)(x)", "([.lambda, [], [x], x])(.abcd)",
      "[.triage, [], ~, [.lambda, [], ~(l, r), l], ~](~(.head, .tail))",
      "# program\r\n[foo,\nbar(a, # comment\n b)] # end",
  };
  for (size_t i = 0; i < NOB_ARRAY_LEN(valid); ++i) { check(valid[i], ERROR_NIL, 0, 0); }
}

static void test_errors(void) {
  check("", ERROR_PARSER, 1, 1);
  check("# empty\n", ERROR_PARSER, 2, 1);
  check("x y", ERROR_PARSER, 1, 3);
  check("()", ERROR_PARSER, 1, 2);
  check("(x,y)", ERROR_PARSER, 1, 3);
  check("~(x)", ERROR_PARSER, 1, 4);
  check("~(x,)", ERROR_PARSER, 1, 5);
  check("~(x,y,z)", ERROR_PARSER, 1, 7);
  check("[,]", ERROR_PARSER, 1, 2);
  check("[a b]", ERROR_PARSER, 1, 4);
  check("[a,\r\n b", ERROR_PARSER, 2, 3);
  check("f(,x)", ERROR_PARSER, 1, 3);
  check("f(x,,y)", ERROR_PARSER, 1, 5);
  check("f([x)]", ERROR_PARSER, 1, 5);
  check("f (x)", ERROR_PARSER, 1, 3);
  check("f#|gap|#[x]", ERROR_PARSER, 1, 9);
  check("f {x}", ERROR_PARSER, 1, 3);
  check("f~{00}", ERROR_PARSER, 1, 2);
  check("x\n.42", ERROR_LEXER, 2, 1);
  check("[x, {", ERROR_LEXER, 1, 5);
  check("f(x)#|", ERROR_LEXER, 1, 5);
}

int main(void) {
  test_expressions();
  test_errors();
  puts("Parser tests passed");
}
