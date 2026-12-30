#!/bin/sh
# Apply inside a temporary 6.12 Linux source tree. OpenHarmony Binder ABI:
# https://github.com/openharmony/kernel_linux_5.10/blob/2d4c72dffe4a20fe9e3892713ce10b659a78981a/include/uapi/linux/android/binder.h
# Capture the actual kernel-authenticated task fields per transaction.
set -eu
file=drivers/android/binder.c
hdr=drivers/android/binder_internal.h
if grep -q mm_caller "$file"; then exit 0; fi
for marker in 't->sender_euid = task_euid' 'trace_binder_transaction_received(t);' 'case BINDER_VERSION:'; do
    test "$(grep -c "$marker" "$file")" = 1
done
sed -i '/^struct binder_thread {$/a\
    u64 mm_caller[5];
/^struct binder_transaction {$/a\
    u64 mm_origin[2];' "$hdr"
sed -i '/t->sender_euid = task_euid/a\
    t->mm_origin[0] = READ_ONCE(current->token);\
    t->mm_origin[1] = READ_ONCE(current->ftoken);
 /trace_binder_transaction_received(t);/i\
        thread->mm_caller[0] = t->mm_origin[0];\
        thread->mm_caller[1] = t->mm_origin[1];\
        thread->mm_caller[2] = 0;\
        thread->mm_caller[3] = 0;\
        thread->mm_caller[4] = t_from ? task_tgid_nr(t_from->proc->tsk) : 0;
 /case BINDER_VERSION:/i\
    case _IOWR(0x62, 30, __u64):\
        if (put_user((__u64)(BIT(0) | BIT(2)), (__u64 __user *)ubuf))\
            ret = -EFAULT;\
        break;\
    case _IOWR(0x62, 31, __u64[4]):\
    case _IOWR(0x62, 32, __u64[5]):\
        if (copy_to_user(ubuf, thread->mm_caller, _IOC_SIZE(cmd)))\
            ret = -EFAULT;\
        break;' "$file"
