# Two occurrences of the same lambda code, two environments.
let make = fun x -> [fun y -> [x; y]] in
let get = fun xs ->
  match xs with [] -> fun y -> [] | h :: t -> h
in
let a = get (make .a) in
let b = get (make .b) in
[a .one; b .two; a .three]
