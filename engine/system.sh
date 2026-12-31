#!/bin/sh
# The system helpers and the local engine share WebKit's private ABI.
# Include the inode and change time so even an in-place security rebuild
# of the same version retires our local copies on the next start.
LC_ALL=C TZ=UTC0 stat -Lc '%d:%i:%s:%y:%z' \
    /usr/lib/libwebkitgtk-6.0.so.4 /usr/lib/libjavascriptcoregtk-6.0.so.1 \
    /usr/lib/webkitgtk-6.0/WebKitWebProcess /usr/lib/webkitgtk-6.0/WebKitNetworkProcess \
    /usr/lib/webkitgtk-6.0/WebKitGPUProcess \
    /usr/lib/webkitgtk-6.0/injected-bundle/libwebkitgtkinjectedbundle.so
