/* libfaketime hands its shared memory down to child processes through FAKETIME_SHARED. The `claude`
 * binary cannot open it and dies, so Claude's own `grep` printed nothing in a faked-time container.
 * Preloaded ahead of libfaketime, this runs after it and takes the variable away again, so every
 * process sets up its own. */
#include <stdlib.h>

__attribute__((constructor)) static void forget_shared(void) { unsetenv("FAKETIME_SHARED"); }
