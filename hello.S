.global _start
.text
_start:
    ldr x19, [sp]
    add x20, sp, #8
loop:
    ldr x1, [x20], #8
    mov x2, #0
length:
    ldrb w3, [x1, x2]
    cbz w3, print
    add x2, x2, #1
    b length
print:
    mov x0, #1
    mov x8, #64
    svc #0
    mov x0, #1
    adr x1, newline
    mov x2, #1
    svc #0
    subs x19, x19, #1
    b.ne loop
    mov x0, #0
    mov x8, #93
    svc #0
newline: .byte 10
