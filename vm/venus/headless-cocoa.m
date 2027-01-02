#import <AppKit/AppKit.h>
#import <objc/runtime.h>
#include <unistd.h>

// The pinned Vee runtime attaches its GL context to a Cocoa view. Keep the
// view alive without ordering its window onto the desktop or taking focus.
static void keepOffscreen(id window, SEL selector, id sender) {}

static BOOL suppressRegularActivation(id app, SEL selector, NSApplicationActivationPolicy policy) {
    return policy != NSApplicationActivationPolicyRegular;
}

__attribute__((constructor))
static void installOffscreenHooks(void) {
    Class win=objc_getClass("NSWindow"), app=objc_getClass("NSApplication");
    Method front=class_getInstanceMethod(win,@selector(orderFront:));
    Method key=class_getInstanceMethod(win,@selector(makeKeyAndOrderFront:));
    Method activation=class_getInstanceMethod(app,@selector(setActivationPolicy:));
    if (!front || !key || !activation) {
        static const char error[]="Macmony: unable to suppress the QEMU Cocoa window\n";
        (void)write(STDERR_FILENO,error,sizeof(error)-1);
        _exit(1);
    }
    method_setImplementation(front,(IMP)keepOffscreen);
    method_setImplementation(key,(IMP)keepOffscreen);
    method_setImplementation(activation,(IMP)suppressRegularActivation);
}
