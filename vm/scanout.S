// ARM64 Linux boot prefix for QEMU virt. The unmodified Image follows at +2 MiB.
// x0 carries the FDT. Keep x0-x3 intact through the jump to Linux.
.text
.global _start
_start:
    b setup
    .long 0
    .quad 0
    .quad 0 // combined image size, filled by vm.py
    .quad 10
    .space 24
    .ascii "ARM\x64"
    .long 0
setup:
    mov x4, #0x9020000
    mov w5, #0x1900 // FW_CFG_FILE_DIR, big endian
    strh w5, [x4, #8]
    mov w6, #0
    mov w7, #4
1:  ldrb w8, [x4]
    add w6, w8, w6, lsl #8
    subs w7, w7, #1
    b.ne 1b
    adr x9, scratch
    adr x10, name
2:  cbz w6, boot
    sub w6, w6, #1
    mov w7, #0
3:  ldrb w8, [x4]
    strb w8, [x9, x7]
    add w7, w7, #1
    cmp w7, #64
    b.ne 3b
    ldr x11, [x9,#8]
    ldr x12, [x10]
    cmp x11,x12
    b.ne 2b
    ldrh w11,[x9,#16]
    ldrh w12,[x10,#8]
    cmp w11,w12
    b.ne 2b
    ldrh w11,[x9,#4]
    rev16 w11,w11
    lsl w11,w11,#16
    add w11,w11,#0x18 // DMA SELECT | WRITE
    rev w11,w11
    str w11,[x9]
    mov w11,#0x1c000000
    str w11,[x9,#4]
    adr x11, config
    rev x11,x11
    str x11,[x9,#8]
    dsb sy
    rev x11,x9
    str x11,[x4,#16]
    dsb sy
boot:
    adr x11,_start
    add x11,x11,#0x200000
    br x11
.balign 16
scratch: .space 64
name: .asciz "etc/ramfb"
.balign 8
config:
    .byte 0,0,0,0,0xfc,0,0,0
    .ascii "42RX" // DRM_FORMAT_XRGB8888 as BE32
    .long 0
    .long 0,0,0 // width, height, pitch
