"""Surface reader only. Output is leaves, forks and fruits with all names intact."""
import re
from v0 import pair, spine

OPS = "lit var lam apply let cons match rec".split()
KEYWORDS = {"fun", "let", "rec", "in", "match", "with"}
TOKEN = re.compile(r"\s+|#[^\n]*|->|::|\.\w+|[^\W\d]\w*|[][();|=]|.", re.UNICODE)


def term(op, *fields):
    payload = fields[-1]
    for field in reversed(fields[:-1]):
        payload = pair(field, payload)
    return pair(spine([None] * OPS.index(op)), payload)


def name(s):
    # Lossless. Two occurrences carry independent, structurally equal data.
    return spine([b".one" if b & (1 << i) else None
                  for b in s.encode("utf-8") for i in reversed(range(8))])


class Parser:
    def __init__(self, source):
        self.items = [(m[0], m.start()) for m in TOKEN.finditer(source)
                      if not (m[0].isspace() or m[0].startswith("#"))]
        self.items.append(("<end>", len(source)))
        self.source = source
        self.i = 0

    @property
    def tok(self):
        return self.items[self.i][0]

    def error(self, msg):
        _, at = self.items[self.i]
        line = self.source.count("\n", 0, at) + 1
        col = at - self.source.rfind("\n", 0, at)
        raise SyntaxError(f"{line}:{col}: {msg}, got {self.tok!r}")

    def take(self, text):
        if self.tok != text:
            return False
        self.i += 1
        return True

    def need(self, text):
        if not self.take(text):
            self.error("expected " + text)

    def is_fruit(self):
        return len(self.tok) > 1 and self.tok.startswith(".")

    def is_name(self):
        return self.tok.isidentifier() and self.tok not in KEYWORDS

    def identifier(self):
        if not self.is_name():
            self.error("expected identifier")
        key = name(self.tok)
        self.i += 1
        return key

    def expression(self):
        if self.take("let"):
            recursive = self.take("rec")
            f = self.identifier()
            if recursive:
                x = self.identifier()
            self.need("=")
            value = self.expression()
            self.need("in")
            body = self.expression()
            return term("rec", f, x, value, body) if recursive else term("let", f, value, body)
        if self.take("fun"):
            param = self.identifier()
            self.need("->")
            return term("lam", param, self.expression())
        if self.take("match"):
            subject = self.expression()
            self.need("with")
            self.need("[")
            self.need("]")
            self.need("->")
            empty = self.expression()
            self.need("|")
            h = self.identifier()
            self.need("::")
            t = self.identifier()
            self.need("->")
            return term("match", subject, empty, h, t, self.expression())
        value = self.atom()
        while self.tok in ("(", "[") or self.is_fruit() or self.is_name():
            value = term("apply", value, self.atom())
        if self.take("::"):
            return term("cons", value, self.expression())
        return value

    def atom(self):
        if self.take("("):
            value = self.expression()
            self.need(")")
            return value
        if self.take("["):
            xs = []
            if not self.take("]"):
                xs.append(self.expression())
                while self.take(";"):
                    xs.append(self.expression())
                self.need("]")
            result = term("lit", None)
            for x in reversed(xs):
                result = term("cons", x, result)
            return result
        if self.is_fruit():
            v = self.tok.encode()
            self.i += 1
            return term("lit", v)
        return term("var", self.identifier())


def parse(text):
    p = Parser(text)
    result = p.expression()
    p.need("<end>")
    return result
