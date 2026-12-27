// Unit tests for doctools/micro_syntax.cc
//
// Usage:
//   doctools/micro-syntax.sh cc-test

// Include the .cc file to test its functions, without its main()
#define MICRO_SYNTAX_TEST
#include "doctools/micro_syntax.cc"

#include "vendor/greatest.h"

// Copy to a heap buffer of the exact size, so ASAN catches reads past the end
bool HereDelim(const char* line, const char* delim) {
  char* copy = strdup(line);
  bool result = LineEqualsHereDelim(copy, delim);
  free(copy);
  return result;
}

TEST here_delim_test() {
  // Matches
  ASSERT(HereDelim("EOF\n", "EOF"));
  ASSERT(HereDelim("EOF", "EOF"));  // last line, no newline
  ASSERT(HereDelim("EOF\r\n", "EOF"));
  ASSERT(HereDelim("EOF \t\n", "EOF"));  // trailing whitespace is OK
  ASSERT(HereDelim("\tEOF\n", "EOF"));    // <<- strips tabs
  ASSERT(HereDelim("\t\tEOF\n", "EOF"));
  ASSERT(HereDelim("_ACAWK\n", "_ACAWK"));
  ASSERT(HereDelim("x\n", "x"));

  // Doesn't match
  ASSERT_FALSE(HereDelim("EOFX\n", "EOF"));
  ASSERT_FALSE(HereDelim("EOF x\n", "EOF"));
  ASSERT_FALSE(HereDelim("xEOF\n", "EOF"));
  ASSERT_FALSE(HereDelim(" EOF\n", "EOF"));  // only tabs are stripped
  ASSERT_FALSE(HereDelim("eof\n", "EOF"));

  // Shorter than the delimiter
  ASSERT_FALSE(HereDelim("EO", "EOF"));
  ASSERT_FALSE(HereDelim("EO\n", "EOF"));
  ASSERT_FALSE(HereDelim("", "EOF"));
  ASSERT_FALSE(HereDelim("\t", "EOF"));
  ASSERT_FALSE(HereDelim("\n", "EOF"));

  PASS();
}

GREATEST_MAIN_DEFS();

int main(int argc, char** argv) {
  GREATEST_MAIN_BEGIN();

  RUN_TEST(here_delim_test);

  GREATEST_MAIN_END();
  return 0;
}
