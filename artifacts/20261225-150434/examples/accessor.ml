# A tiny compiler written in the guest language.
# A path is a list of instructions. [] takes the head, [.] the tail.
# Compile the rest once, then return a function that closes over that code.
let rec compile path =
  match path with
    [] -> fun x -> x
  | op :: rest ->
      let next = compile rest in
      match op with
        [] -> fun row ->
          (match row with [] -> .missing | h :: t -> next h)
      | mark :: unused -> fun row ->
          (match row with [] -> .missing | h :: t -> next t)
in
let tail = [.tail] in
let head = [] in
let get = compile [tail; head; head] in
[get [.alice; [.read; .write]]; get [.bob; [.admin]]; get [.eve; []]]
