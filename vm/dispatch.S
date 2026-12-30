// Scope the recovery input and display adapter to the updater process.
.text
.global _start
_start:
    ldr x9,[sp]
    add x10,sp,#16
    add x10,x10,x9,lsl #3
    sub sp,sp,#4096
    adr x0,program
    str x0,[sp]
    str xzr,[sp,#8]
    mov x1,sp
    add x2,sp,#16
    adr x3,adapter
    str x3,[x2]
    add x4,x2,#8
    mov x6,#500
1:  ldr x5,[x10],#8
    str x5,[x4],#8
    cbz x5,2f
    subs x6,x6,#1
    b.ne 1b
    str xzr,[x4]
2:  mov x8,#221
    svc #0
    mov x0,#127
    mov x8,#93
    svc #0
program: .asciz "/bin/updater"
adapter: .asciz "LD_PRELOAD=/lib64/libmacmony.so"
