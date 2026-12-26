# Curried, recursive map. Keep each capture across the shadowing let.
let rec map f =
  fun xs ->
    match xs with
      [] -> []
    | h :: t -> f h :: map f t
in
let prefix = .before in
let mark = fun x -> [prefix; x] in
let prefix = .after in
map mark [.a; .b; prefix]
