import unittest

import evaluator as ev
import syntax


SHAPES = r'''\[a, ~[l,r]]
    ?[.*, .fork] ~[a, ~[l,r]]
    ?[.*, .fruit] ~[a, l]
    ?[.*, .leaf] a'''

TWO_POSITIONS = r'''\[~[h1,t1], ~[h2,t2]]
    ?[.fork, .leaf] {fl}
    ?[.fork, .fruit] ~[t1, h2]
    ?[.*, .*] {other}'''


def term(source, **bindings):
    return ev.Term(ev.parse(source), ev.Scope({name.encode(): value for name, value in bindings.items()}))


def run(source, **bindings):
    return ev.execute(term(source, **bindings), step_limit=200)


class ExecutionTests(unittest.TestCase):
    def test_december_trace_uses_operand_context(self):
        result = run(r'(\[x] x(a))(\[x] x)', a=term('5'))
        self.assertEqual(ev.display(result), '5')

    def test_operand_sees_local_7_instead_of_outer_5(self):
        result = run(r'(\[a] (\[x] x)(a))(7)', a=term('5'))
        self.assertEqual(ev.display(result), '7')

    def test_scope_extension_replaces_only_holes_and_appends(self):
        old = ev.Scope({b'x': term('5'), b'y': ev.LINKED})
        incoming = ev.Scope({b'x': term('7'), b'y': term('.yes'), b'z': term('.new')})
        self.assertEqual(ev.display(old.ext(incoming).entries[b'x']), '5')
        self.assertEqual(ev.display(old.ext(incoming).entries[b'y']), '{.yes}')
        self.assertEqual(ev.display(old.ext(incoming).entries[b'z']), '{.new}')
        self.assertEqual(ev.display(old.shad(incoming.entries).entries[b'x']), '7')

    def test_partial_application_updates_every_body_in_one_step(self):
        before = ev.open_lambda(term(SHAPES))
        argument = term('{p}')
        state = ev.step(ev.Focus(before, (argument,)))
        self.assertIsInstance(state, ev.Focus)
        partial = state.value
        self.assertIsInstance(partial, ev.Lambda)
        self.assertFalse(state.enter)
        self.assertEqual(len(partial.arguments), 1)
        self.assertEqual(len(partial.cases), 3)
        for old, new in zip(before.cases, partial.cases):
            self.assertIs(old.body.tree, new.body.tree)
            self.assertIs(old.body.scope.entries[b'a'], ev.LINKED)
            self.assertIs(new.body.scope.entries[b'a'], argument)
            self.assertIs(new.body.scope.entries[b'l'], ev.LINKED)
            self.assertIs(new.body.scope.entries[b'r'], ev.LINKED)

    def test_shapes_complete_same_partial_in_three_ways(self):
        partial = run(f'({SHAPES})({{p}})')
        for argument, expected in (
            ('~[{b},{c}]', '~[{p}, ~[{b}, {c}]]'),
            ('{d}', '~[{p}, {d}]'),
            ('~', '{p}'),
        ):
            with self.subTest(argument=argument):
                self.assertEqual(ev.display(run(f'g({argument})', g=partial)), expected)
        self.assertEqual(len(partial.arguments), 1)

    def test_two_positions_waits_until_saturation(self):
        partial = run(f'({TWO_POSITIONS})(~[{{a}},{{b}}])')
        other = run(f'({TWO_POSITIONS})({{x}})')
        self.assertIsInstance(partial, ev.Lambda)
        self.assertEqual(ev.display(run('g(~)', g=partial)), '{fl}')
        self.assertEqual(ev.display(run('g({c})', g=partial)), '~[{b}, {c}]')
        self.assertEqual(ev.display(run('g({c})', g=other)), '{other}')

    def test_first_matching_case_wins(self):
        func = term(r'\[~[h,t]] ?[.fork] {first} ?[.*] {any} ?[.fork] {shadowed}')
        for operand, expected in (('~[{1},{2}]', '{first}'), ('{z}', '{any}'), ('~', '{any}')):
            with self.subTest(operand=operand):
                self.assertEqual(ev.display(run(f'f({operand})', f=func)), expected)

    def test_shape_inspection_follows_contextual_links(self):
        result = run(r'''(\[x] (\[~[l,r]] ?[.fork]
                       (\[v] ?[.fruit] .fruit ?[.*] .other)(l))(~[x,~]))({payload})''')
        self.assertEqual(ev.display(result), '{.fruit}')

    def test_runtime_tree_uses_a_runtime_name_in_both_link_ends(self):
        builder = term(r'''\[name]
          [[{:lambda}], ~, [[[[{:id}], name]]], ~[[.*], [[{:id}], name]]]''')
        for name in ('x', 'имя'):
            with self.subTest(name=name):
                function = run(f'build({{{name}}})', build=builder)
                self.assertEqual(ev.kind(function.tree), ev.LAMBDA)
                self.assertEqual(ev.open_lambda(function).positions, ((name.encode(),),))
                self.assertEqual(ev.display(run('f({hello})', f=function)), '{hello}')

    def test_declaration_masks_outer_same_byte_name_in_constructed_lambda(self):
        source = r'''(\[x]
            [[{:lambda}], ~, [[[[{:id}], {x}]]], ~[[.*], [[{:id}], {x}]]]
        )(5)(7)'''
        self.assertEqual(ev.display(run(source)), '7')

    def test_shared_body_has_separate_links_across_calls(self):
        function = term(r'\[x,y] ~[x,y]')
        first = run('f(.one)', f=function)
        second = run('f(.two)', f=function)
        self.assertIs(first.cases[0].body.tree, second.cases[0].body.tree)
        self.assertEqual(ev.display(run('f(.tail)', f=first)), '~[{.one}, {.tail}]')
        self.assertEqual(ev.display(run('f(.tail)', f=second)), '~[{.two}, {.tail}]')

    def test_runtime_header_and_case_row_can_be_contextual_lists(self):
        builder = term(r'\[header,row] [[{:lambda}], ~, header, row]')
        func = run('build([[[[{:id}], {x}]]], ~[[.*], [[{:id}], {x}]])', build=builder)
        self.assertEqual(ev.display(run('f(.payload)', f=func)), '{.payload}')

    def test_unresolved_identifier_operand_remains_its_own_hole(self):
        partial = run(r'(\[p,q] ~[p,q])(i)')
        result = run('f({w})', f=partial)
        left, right = ev.parts_of(result)
        hole = ev.follow(left)
        self.assertEqual(ev.identifier_name(hole), b'i')
        self.assertIsNone(ev.binding(hole))
        self.assertEqual(ev.display(right), '{w}')

    def test_application_result_is_inert_even_after_following_a_link(self):
        result = run(r'(\[seed] (\[x] x)((\[t] t)(seed)))(.datum)')
        self.assertEqual(ev.kind(result.tree), ev.APPLICATION)
        self.assertEqual(ev.display(ev.execute(result)), '{.datum}')

    def test_application_as_operand_can_be_inspected_as_fork(self):
        result = run(r'(\[~[l,r]] ?[.fork] .fork)((\[x] x)(.unused))')
        self.assertEqual(ev.display(result), '{.fork}')

    def test_an_unused_operand_is_never_entered(self):
        result = run(r'(\[x] .done)(missing(.bad))')
        self.assertEqual(ev.display(result), '{.done}')

    def test_a_hole_is_a_contextual_result(self):
        result = run(r'(\[x] z)({a})')
        self.assertEqual(ev.identifier_name(result), b'z')
        self.assertIsNone(ev.binding(result))

    def test_a_linked_but_unbound_result_aborts(self):
        with self.assertRaisesRegex(ev.Abort, 'unbound identifier right'):
            run(r'(\[~[left,right]] ?[.leaf] right)(~)')

    def test_linked_unbound_operand_can_be_ignored(self):
        result = run(r'(\[~[left,right]] ?[.leaf] (\[x] .ok)(right))(~)')
        self.assertEqual(ev.display(result), '{.ok}')

    def test_an_application_returned_as_operator_is_not_driven(self):
        with self.assertRaisesRegex(ev.Abort, 'not a lambda'):
            run(r'(\[x] x)((\[y] y)(.a))(.b)')

    def test_abort_cases_from_the_november_experiment(self):
        cases = (
            (r'(\[x] ?[.leaf] ~)({arg})', 'no case matches'),
            (r'(\[x] ?[.fork] ~)(~[{a},{b}])', 'two-name position'),
            (r'(\[x,y] ?[.*] ~)({arg})', 'cover every parameter'),
            (r'[[{:lambda}], ~, [[[[{:id}], {x}]]]]({arg})', 'at least one case'),
            ('missing(.arg)', 'not a lambda'),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                with self.assertRaisesRegex(ev.Abort, expected):
                    run(source)


class SyntaxTests(unittest.TestCase):
    def test_dot_symbols_are_fruits_with_the_dot_included(self):
        self.assertEqual(ev.parse('.data'), b'.data')
        self.assertEqual(ev.parse('.*'), b'.*')
        self.assertEqual(ev.parse('.::'), b'.::')
        self.assertEqual(ev.parse('.<:'), b'.<:')

    def test_postfix_chain_is_left_to_right(self):
        self.assertEqual(ev.parse('a.b(x)'), ev.parse('a(.b)(x)'))
        self.assertEqual(ev.parse('a .b(x)'), ev.parse('a(.b)(x)'))
        self.assertNotEqual(ev.parse('a.b(x)'), ev.parse('a(.b(x))'))
        self.assertEqual(ev.display(run(r'(\[x,y] y).a.b')), '{.b}')

    def test_continuation_and_nested_comment(self):
        value = run('(\\[x] x) ...\n #| nested #| item |# comment |# .data')
        self.assertEqual(ev.display(value), '{.data}')
        self.assertEqual(ev.parse('#; comment\n.data'), b'.data')

    def test_dot_must_touch_name_and_row_shapes_must_be_symbols(self):
        with self.assertRaises(syntax.ParseError):
            ev.parse('. data')
        with self.assertRaises(syntax.ParseError):
            ev.parse(r'\[x] ?[leaf] x')


if __name__ == '__main__':
    unittest.main()
