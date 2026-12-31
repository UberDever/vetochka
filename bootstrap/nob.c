// clang-format off
/*
{ NOB_BUILD_LINUX: cc -fsanitize=address -D_POSIX_C_SOURCE=200809L --std=c99 -Wall -Wextra -I.. -o build/nob bootstrap/nob.c }
*/
// clang-format on
#define NOB_IMPLEMENTATION
#include "nob.h"
#define FLAG_IMPLEMENTATION
#include "flag.h"

int main(int argc, char** argv) {
  NOB_GO_REBUILD_URSELF(argc, argv);
  Nob_Cmd cmd = {0};

  //   if (!flag_parse(argc, argv)) {
  //     fprintf(stderr, "Usage: %s [OPTIONS]\n", flag_program_name());
  //     flag_print_options(stderr);
  //     flag_print_error(stderr);
  //     return 1;
  //   }

  nob_cmd_append(
      &cmd,
      "cc",
      "-DPROJECT_ROOT=\".\"",
      "-Wall",
      "-Wextra",
      "-g",
      "-O0",
      "-fno-omit-frame-pointer",
      "-fsanitize=address,undefined",
      "-o",
      "build/vetochka.sanitized",
      "bootstrap/bootstrap.c",
      "bootstrap/headeronly.c");
  if (!nob_cmd_run(&cmd)) { return 1; }

  nob_cmd_append(
      &cmd,
      "cc",
      "-DPROJECT_ROOT=\".\"",
      "-Wall",
      "-Wextra",
      "-g",
      "-O0",
      "-o",
      "build/vetochka.debug",
      "bootstrap/bootstrap.c",
      "bootstrap/headeronly.c");
  if (!nob_cmd_run(&cmd)) { return 1; }

  nob_cmd_free(cmd);
  return 0;
}
